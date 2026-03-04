"""
Multiprocess DXF Layer Processor

Uses multiprocessing to process DXF layers in parallel, bypassing the Python GIL.
Each worker reads raw entities from the database (indexed by DXFEntityIndexer)
and converts them into WallSegment objects.
"""
import time
import os
import json
import math
import sqlite3
import concurrent.futures
import multiprocessing
from typing import List, Dict, Any, Tuple, Optional

from app.input.dxf_parser import DXFParser, WallSegment
from app.business.precision_config import round_point, round_vertices
from app.input.dxf_stream_parser.block_resolver import BlockResolver
from app.input.dxf_stream_parser.indexer import DXFEntityIndexer
from app.input.dxf_stream_parser.entity_parsers.insert import InsertExpander, InsertEntity, InsertParser
from app.input.dxf_stream_parser.entity_parsers.line import LineParser
from app.input.dxf_stream_parser.entity_parsers.lwpolyline import LWPolylineParser
from app.input.dxf_stream_parser.entity_parsers.arc import ArcParser
from app.input.dxf_stream_parser.entity_parsers.circle import CircleParser
from app.input.dxf_stream_parser.entity_parsers.spline import SplineParser
from app.input.dxf_stream_parser.entity_parsers.ellipse import EllipseParser
from app.input.dxf_stream_parser.entity_parsers.polyline import PolylineParser
from app.input.dxf_stream_parser.entity_parsers.hatch import HatchParser

# Minimum segment length to keep (filters out degenerate micro-segments)
_MIN_SEGMENT_LENGTH = 0.1

def _vertices_to_segments(
    vertices: List[Tuple[float, float]],
    layer: str,
    entity_type: str,
    id_prefix: str,
    segment_counter: int,
    parent_entity_id: Optional[str] = None,
) -> List[WallSegment]:
    """Convert a vertex list into individual line WallSegments.

    Multi-vertex entities (polylines, arcs, etc.) are decomposed into
    consecutive two-point segments. Single-line entities (exactly 2 vertices)
    are kept as-is with their original entity_type.

    Args:
        vertices: Rounded (x, y) coordinate list.
        layer: DXF layer name.
        entity_type: Original DXF entity type (used only for 2-vertex entities).
        id_prefix: Prefix for generating unique segment IDs.
        segment_counter: Current count of parsed segments (for unique IDs).
        parent_entity_id: If set, marks segments as children of a parent entity.

    Returns:
        List of WallSegment objects (may be empty if all segments are too short).
    """
    result: List[WallSegment] = []

    if len(vertices) > 2:
        # Decompose multi-vertex entity into individual line segments
        p_id = parent_entity_id or f"{id_prefix}_{segment_counter}"
        for idx in range(len(vertices) - 1):
            p1 = vertices[idx]
            p2 = vertices[idx + 1]
            dx = p2[0] - p1[0]
            dy = p2[1] - p1[1]
            seg_length = math.sqrt(dx * dx + dy * dy)
            if seg_length < _MIN_SEGMENT_LENGTH:
                continue
            result.append(WallSegment(
                id=f"{p_id}_{idx}",
                layer=layer,
                entity_type="LINE",
                start_point=p1,
                end_point=p2,
                length=seg_length,
                vertices=None,
                parent_entity_id=p_id,
                line_index=idx,
            ))
    elif len(vertices) == 2:
        p1 = vertices[0]
        p2 = vertices[1]
        dx = p2[0] - p1[0]
        dy = p2[1] - p1[1]
        seg_length = math.sqrt(dx * dx + dy * dy)
        if seg_length >= _MIN_SEGMENT_LENGTH:
            result.append(WallSegment(
                id=f"w_{id_prefix}_{segment_counter}",
                layer=layer,
                entity_type=entity_type,
                start_point=p1,
                end_point=p2,
                length=seg_length,
                vertices=None,
            ))

    return result


def _build_entity_parsers() -> Dict[str, Any]:
    """Create a fresh set of entity parsers for a worker process."""
    return {
        "LINE": LineParser(),
        "LWPOLYLINE": LWPolylineParser(),
        "POLYLINE": PolylineParser(),
        "ARC": ArcParser(),
        "CIRCLE": CircleParser(),
        "SPLINE": SplineParser(),
        "ELLIPSE": EllipseParser(),
        "INSERT": InsertParser(),
        "HATCH": HatchParser(),
    }


def worker_process_layers(project_id: int, db_path: str, layers: List[str],
                          insunits: int = 0) -> List[WallSegment]:
    """Worker function: runs in an independent process.

    Reads raw DXF entities from the database (pre-indexed by DXFEntityIndexer)
    and converts them into WallSegment objects.

    Args:
        project_id: Project ID.
        db_path: Path to SQLite database.
        layers: Layer names this worker is responsible for.
        insunits: DXF INSUNITS value (passed from coordinator to avoid re-query).

    Returns:
        List of parsed WallSegment objects (must be picklable).
    """
    pid = os.getpid()
    print(f"[Worker-{pid}] Started, processing {len(layers)} layers...")

    conn = None
    try:
        start_time = time.time()

        # 1. Initialize BlockResolver from DB
        block_resolver = BlockResolver(filepath=None)
        block_resolver.load_from_db(project_id, db_path)

        # 2. Initialize parsers and INSERT expander
        expander = InsertExpander(block_resolver)
        parsers = _build_entity_parsers()

        # 3. Read raw entities from database
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        placeholders = ','.join('?' * len(layers))
        cursor.execute(f"""
            SELECT type, data_json, layer
            FROM dxf_raw_entities
            WHERE project_id = ? AND (layer IN ({placeholders}) OR type = 'INSERT')
        """, [project_id] + layers)

        raw_entities = cursor.fetchall()
        print(f"[Worker-{pid}] Read {len(raw_entities)} raw entities (INSUNITS={insunits})")

        parsed_segments: List[WallSegment] = []
        target_layers = set(layers)

        for row in raw_entities:
            etype = row['type']
            layer = row['layer']
            try:
                pairs_list = json.loads(row['data_json'])
                pairs = [(p[0], p[1]) for p in pairs_list]

                # === INSERT entities: expand block references ===
                if etype == "INSERT":
                    base_insert = parsers["INSERT"].parse(pairs)
                    if not base_insert:
                        continue
                    insert_data = InsertEntity(
                        block_name=base_insert.raw_params['block_name'].upper(),
                        layer=base_insert.layer,
                        insert_point=base_insert.raw_params['insert_point'],
                        x_scale=base_insert.raw_params['x_scale'],
                        y_scale=base_insert.raw_params['y_scale'],
                        z_scale=base_insert.raw_params['z_scale'],
                        rotation=base_insert.raw_params['rotation'],
                        color=base_insert.color,
                    )
                    for entity in expander.expand(insert_data):
                        if entity.layer not in target_layers:
                            continue
                        vertices = round_vertices(entity.vertices, insunits) if entity.vertices else []
                        new_segs = _vertices_to_segments(
                            vertices, entity.layer, entity.entity_type,
                            f"ie_{pid}", len(parsed_segments),
                            parent_entity_id=f"ie_{pid}_{len(parsed_segments)}",
                        )
                        parsed_segments.extend(new_segs)

                # === HATCH entities: decompose boundary loops ===
                elif etype == "HATCH":
                    entity = parsers["HATCH"].parse(pairs)
                    if not entity:
                        continue
                    loops = entity.raw_params.get("loops", [])
                    if not loops and entity.vertices:
                        loops = [entity.vertices]
                    parent_id = f"h_{pid}_{len(parsed_segments)}"
                    for loop_idx, loop in enumerate(loops):
                        if len(loop) < 2:
                            continue
                        rounded_loop = round_vertices(loop, insunits)
                        for seg_idx in range(len(rounded_loop) - 1):
                            p1 = rounded_loop[seg_idx]
                            p2 = rounded_loop[seg_idx + 1]
                            dx = p2[0] - p1[0]
                            dy = p2[1] - p1[1]
                            length = math.sqrt(dx * dx + dy * dy)
                            if length < _MIN_SEGMENT_LENGTH:
                                continue
                            parsed_segments.append(WallSegment(
                                id=f"{parent_id}_{loop_idx}_{seg_idx}",
                                layer=layer,
                                entity_type="LINE",
                                start_point=p1,
                                end_point=p2,
                                length=length,
                                vertices=None,
                                parent_entity_id=parent_id,
                                line_index=seg_idx,
                            ))

                # === Standard entities (LINE, LWPOLYLINE, ARC, etc.) ===
                else:
                    if layer not in target_layers:
                        continue
                    parser = parsers.get(etype)
                    if not parser:
                        continue
                    entity = parser.parse(pairs)
                    if not entity:
                        continue
                    vertices = round_vertices(entity.vertices, insunits) if entity.vertices else []
                    new_segs = _vertices_to_segments(
                        vertices, layer, etype,
                        f"p_{pid}", len(parsed_segments),
                        parent_entity_id=f"p_{pid}_{len(parsed_segments)}" if len(vertices) > 2 else None,
                    )
                    parsed_segments.extend(new_segs)

            except Exception:
                pass  # Silently skip unparseable entities

        elapsed = time.time() - start_time
        print(f"[Worker-{pid}] Done, produced {len(parsed_segments)} segments ({elapsed:.2f}s)")
        return parsed_segments

    except Exception as e:
        print(f"[Worker-{pid}] Error: {e}")
        import traceback
        traceback.print_exc()
        return []
    finally:
        if conn:
            conn.close()

class MultiprocessLayerCoordinator:
    """Coordinates parallel layer processing across multiple worker processes.

    Splits the requested layers into chunks, dispatches them to worker processes,
    and collects the resulting WallSegment objects.
    """

    # Upper bound on workers (DB I/O becomes the bottleneck beyond ~6)
    _MAX_WORKER_CAP = 6

    def __init__(self, max_workers: Optional[int] = None):
        """Initialize the coordinator.

        Args:
            max_workers: Maximum worker processes. Defaults to CPU core count
                         (capped at _MAX_WORKER_CAP).
        """
        cpu_count = max_workers or multiprocessing.cpu_count()
        self.max_workers = min(cpu_count, self._MAX_WORKER_CAP)

    def _query_insunits(self, project_id: int, db_path: str) -> int:
        """Query INSUNITS from the database (single lookup for all workers)."""
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT insunits FROM projects WHERE id = ?", (project_id,))
            row = cursor.fetchone()
            conn.close()
            insunits = (row[0] or 0) if row else 0
            print(f"[Multiprocess] INSUNITS={insunits}")
            return insunits
        except Exception as e:
            print(f"[Multiprocess] Failed to query INSUNITS: {e}, using default 0")
            return 0

    def _partition_layers(self, layers: List[str]) -> List[List[str]]:
        """Split layer list into roughly equal-sized chunks for workers."""
        chunk_size = max(1, (len(layers) + self.max_workers - 1) // self.max_workers)
        chunks = [layers[i:i + chunk_size] for i in range(0, len(layers), chunk_size)]
        return [c for c in chunks if c]

    def process_layers_concurrently(self, project_id: int, filepath: str,
                                    layers: List[str],
                                    db_path: Optional[str] = None) -> List[WallSegment]:
        """Process DXF layers in parallel using multiple worker processes.

        Args:
            project_id: Project ID.
            filepath: Path to the DXF file (used to ensure index exists).
            layers: Layer names to process.
            db_path: Path to SQLite database (default: wall_calculator.db).

        Returns:
            Combined list of WallSegment objects from all workers.
        """
        if not layers:
            return []

        layers = [layer_name.upper() for layer_name in layers]
        if not db_path:
            db_path = os.path.abspath(os.path.join("data", "wall_calculator.db"))

        start_time = time.time()
        print(f"[Multiprocess] Processing {len(layers)} layers with {self.max_workers} workers")

        # Ensure entity index exists
        indexer = DXFEntityIndexer(filepath, project_id, db_path)
        indexer.index()

        # Pre-fetch INSUNITS once for all workers
        insunits = self._query_insunits(project_id, db_path)

        # Partition layers across workers
        layer_chunks = self._partition_layers(layers)
        print(f"[Multiprocess] Split into {len(layer_chunks)} task chunks")

        # Dispatch parallel tasks (use 'spawn' for Windows compatibility)
        all_segments: List[WallSegment] = []
        ctx = multiprocessing.get_context('spawn')
        with concurrent.futures.ProcessPoolExecutor(
            max_workers=self.max_workers, mp_context=ctx
        ) as executor:
            future_to_chunk = {
                executor.submit(worker_process_layers, project_id, db_path, chunk, insunits): chunk
                for chunk in layer_chunks
            }
            for future in concurrent.futures.as_completed(future_to_chunk):
                chunk = future_to_chunk[future]
                try:
                    segments = future.result()
                    all_segments.extend(segments)
                except Exception as e:
                    print(f"[Multiprocess] Task failed ({chunk}): {e}")
                    import traceback
                    traceback.print_exc()

        elapsed = time.time() - start_time
        print(f"[Multiprocess] Done! {len(all_segments)} segments in {elapsed:.2f}s")

        return all_segments
