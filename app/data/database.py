"""
SQLite Database Manager for Wall Quantity Calculator
管理專案、牆類型對應、線段資料的儲存與讀取
"""
import sqlite3
import json
from datetime import datetime
from typing import List, Dict, Optional, Tuple
from pathlib import Path

class DatabaseManager:
    """SQLite 資料庫管理器"""
    
    def __init__(self, db_path: str = "wall_calculator.db"):
        self.db_path = db_path
        self.conn = None
        self._connect()
        self._create_tables()
    
    def _connect(self):
        """建立資料庫連線"""
        # 使用 check_same_thread=False 允許多線程使用（Flask 會自動處理並發）
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row  # 讓查詢結果可以用欄位名稱存取
        print(f"[OK] 已連接資料庫: {self.db_path}")
    
    def _create_tables(self):
        """建立資料表結構"""
        cursor = self.conn.cursor()
        
        # 專案表 - 每個 DXF 檔案對應一個專案
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                source_file TEXT,
                insunits INTEGER DEFAULT 0,
                coordinate_precision INTEGER DEFAULT 2,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                notes TEXT
            )
        """)

        # 結構物/棟別表 - 一個專案可包含多棟建築物
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS buildings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                building_code TEXT NOT NULL,
                building_name TEXT NOT NULL,
                is_basement INTEGER DEFAULT 0,
                display_order INTEGER DEFAULT 0,
                notes TEXT,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                UNIQUE(project_id, building_code)
            )
        """)

        # 樓層表 - 每棟建築可包含多個樓層
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS floors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                building_id INTEGER NOT NULL,
                floor_code TEXT NOT NULL,
                floor_name TEXT NOT NULL,
                floor_level INTEGER,
                is_combined INTEGER DEFAULT 0,
                display_order INTEGER DEFAULT 0,
                notes TEXT,
                FOREIGN KEY (building_id) REFERENCES buildings(id) ON DELETE CASCADE,
                UNIQUE(building_id, floor_code)
            )
        """)

        # 牆類型定義表 - 使用者可自訂的分類系統
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS wall_categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                category_code TEXT NOT NULL,
                category_name TEXT NOT NULL,
                height_type TEXT,
                height_formula TEXT,
                color TEXT DEFAULT '#888888',
                line_weight REAL DEFAULT 1.0,
                display_order INTEGER DEFAULT 0,
                wall_thickness REAL DEFAULT NULL,
                wall_thickness_tolerance REAL DEFAULT 1.0,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                UNIQUE(project_id, category_code)
            )
        """)
        
        # 圖層對應表 - DXF 圖層 → 牆類型的對應關係
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS layer_mappings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                dxf_layer_name TEXT NOT NULL,
                category_id INTEGER,
                auto_detected INTEGER DEFAULT 0,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY (category_id) REFERENCES wall_categories(id) ON DELETE SET NULL,
                UNIQUE(project_id, dxf_layer_name)
            )
        """)
        
        # 線段表 - 儲存所有解析出的牆線段
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS wall_segments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                floor_id INTEGER,
                segment_uid TEXT NOT NULL,
                dxf_layer TEXT NOT NULL,
                category_id INTEGER,
                entity_type TEXT NOT NULL,
                start_x REAL NOT NULL,
                start_y REAL NOT NULL,
                end_x REAL NOT NULL,
                end_y REAL NOT NULL,
                length REAL NOT NULL,
                vertices_json TEXT,
                is_modified INTEGER DEFAULT 0,
                is_merged INTEGER DEFAULT 0,
                merged_into_id INTEGER DEFAULT NULL,
                merge_excluded INTEGER DEFAULT 0,
                notes TEXT,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY (floor_id) REFERENCES floors(id) ON DELETE SET NULL,
                FOREIGN KEY (category_id) REFERENCES wall_categories(id) ON DELETE SET NULL,
                FOREIGN KEY (merged_into_id) REFERENCES wall_segments(id) ON DELETE SET NULL,
                UNIQUE(project_id, segment_uid)
            )
        """)
        
        # 編輯歷史表 - 追蹤使用者的編輯操作 (可選)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS edit_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                segment_id INTEGER,
                action TEXT NOT NULL,
                old_value TEXT,
                new_value TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY (segment_id) REFERENCES wall_segments(id) ON DELETE CASCADE
            )
        """)

        # 合併線段記錄表 - 追蹤平行牆體合併關係
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS merged_segments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                primary_segment_id INTEGER NOT NULL,
                merged_segment_id INTEGER NOT NULL,
                parallel_distance REAL NOT NULL,
                overlap_length REAL NOT NULL,
                overlap_start_x REAL,
                overlap_start_y REAL,
                overlap_end_x REAL,
                overlap_end_y REAL,
                merge_method TEXT DEFAULT 'auto',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY (primary_segment_id) REFERENCES wall_segments(id) ON DELETE CASCADE,
                FOREIGN KEY (merged_segment_id) REFERENCES wall_segments(id) ON DELETE CASCADE,
                UNIQUE(primary_segment_id, merged_segment_id)
            )
        """)

        # 平行群組表 - 追蹤平行線段群組（含重疊物件）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS parallel_groups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                is_overlap INTEGER NOT NULL DEFAULT 0,
                primary_segment_id INTEGER NOT NULL,
                member_count INTEGER NOT NULL DEFAULT 0,
                min_distance REAL NOT NULL DEFAULT 0,
                max_distance REAL NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY (primary_segment_id) REFERENCES wall_segments(id) ON DELETE CASCADE
            )
        """)

        # 平行群組成員表 - 記錄群組內的線段
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS parallel_group_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                segment_id INTEGER NOT NULL,
                distance_to_primary REAL NOT NULL DEFAULT 0,
                FOREIGN KEY (group_id) REFERENCES parallel_groups(id) ON DELETE CASCADE,
                FOREIGN KEY (segment_id) REFERENCES wall_segments(id) ON DELETE CASCADE,
                UNIQUE(group_id, segment_id)
            )
        """)

        # 共線合併記錄表 - 追蹤共線重疊線段的合併歷史
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS collinear_merge_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                layer TEXT NOT NULL,
                source_segment_ids TEXT NOT NULL,
                original_total_length REAL NOT NULL,
                merged_length REAL NOT NULL,
                duplicate_length_removed REAL NOT NULL,
                merged_start_x REAL,
                merged_start_y REAL,
                merged_end_x REAL,
                merged_end_y REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)

        # 中心線表 - 儲存計算出的中心線段
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS centerlines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                source_segment_1_id INTEGER NOT NULL,
                source_segment_2_id INTEGER NOT NULL,
                layer TEXT NOT NULL,
                wall_thickness REAL NOT NULL,
                start_x REAL NOT NULL,
                start_y REAL NOT NULL,
                end_x REAL NOT NULL,
                end_y REAL NOT NULL,
                length REAL NOT NULL,
                is_broken INTEGER DEFAULT 0,
                parent_centerline_id INTEGER DEFAULT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY (source_segment_1_id) REFERENCES wall_segments(id) ON DELETE CASCADE,
                FOREIGN KEY (source_segment_2_id) REFERENCES wall_segments(id) ON DELETE CASCADE,
                FOREIGN KEY (parent_centerline_id) REFERENCES centerlines(id) ON DELETE SET NULL
            )
        """)

        # 中心線節點表 - 儲存中心線交叉點
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS centerline_nodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                position_x REAL NOT NULL,
                position_y REAL NOT NULL,
                node_type TEXT NOT NULL DEFAULT 'intersection',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)

        # 中心線-節點關係表 - 記錄哪些中心線連接到哪些節點
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS centerline_node_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                node_id INTEGER NOT NULL,
                centerline_id INTEGER NOT NULL,
                FOREIGN KEY (node_id) REFERENCES centerline_nodes(id) ON DELETE CASCADE,
                FOREIGN KEY (centerline_id) REFERENCES centerlines(id) ON DELETE CASCADE,
                UNIQUE(node_id, centerline_id)
            )
        """)

        # 原始實體表 - 儲存 DXF 解析出的原始實體資料（用於平行處理）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS dxf_raw_entities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                layer TEXT NOT NULL,
                type TEXT NOT NULL,
                data_json TEXT NOT NULL,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)

        # 圖塊定義表 - 儲存 DXF 圖塊定義
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS dxf_blocks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                base_point_json TEXT,
                data_json TEXT,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                UNIQUE(project_id, name)
            )
        """)

        # 計算結果表 - 儲存「計算物件」步驟產生的中心線數據（與統計分離）
        # 使用者按「計算物件」後，結果會儲存在此表，可供後續「統計」使用
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS calculated_centerlines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                segment_id INTEGER NOT NULL,
                source_segment_1_id INTEGER NOT NULL,
                source_segment_2_id INTEGER NOT NULL,
                layer TEXT NOT NULL,
                wall_thickness REAL NOT NULL,
                start_x REAL NOT NULL,
                start_y REAL NOT NULL,
                end_x REAL NOT NULL,
                end_y REAL NOT NULL,
                length REAL NOT NULL,
                is_confirmed INTEGER DEFAULT 0,
                calculation_batch_id TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY (segment_id) REFERENCES wall_segments(id) ON DELETE CASCADE,
                UNIQUE(project_id, segment_id)
            )
        """)

        # 計算批次記錄表 - 追蹤每次「計算物件」操作
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS calculation_batches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL,
                batch_id TEXT NOT NULL,
                segment_count INTEGER NOT NULL,
                centerline_count INTEGER NOT NULL,
                total_length REAL NOT NULL,
                uncovered_count INTEGER NOT NULL,
                uncovered_length REAL NOT NULL,
                insunits INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                UNIQUE(project_id, batch_id)
            )
        """)

        # 計算結果細節表 - 儲存每條中心線的詳細資訊
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS calculated_centerline_details (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_id TEXT NOT NULL,
                project_id INTEGER NOT NULL,
                source_segment_1_id INTEGER NOT NULL,
                source_segment_2_id INTEGER NOT NULL,
                layer TEXT NOT NULL,
                wall_thickness REAL NOT NULL,
                start_x REAL NOT NULL,
                start_y REAL NOT NULL,
                end_x REAL NOT NULL,
                end_y REAL NOT NULL,
                length REAL NOT NULL,
                pairing_info TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
        """)

        # 未配對線段記錄表 - 儲存計算時未能配對的線段
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS uncovered_segments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_id TEXT NOT NULL,
                project_id INTEGER NOT NULL,
                segment_id INTEGER NOT NULL,
                layer TEXT NOT NULL,
                length REAL NOT NULL,
                start_x REAL NOT NULL,
                start_y REAL NOT NULL,
                end_x REAL NOT NULL,
                end_y REAL NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY (segment_id) REFERENCES wall_segments(id) ON DELETE CASCADE
            )
        """)
        
        # 建立索引
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_raw_entities_layer ON dxf_raw_entities(project_id, layer)")

        self.conn.commit()

        # 執行資料庫遷移（為既有資料表新增欄位）- 必須在建立索引之前
        self._migrate_database()

        # 建立索引以提升查詢效能（在遷移之後，確保欄位存在）
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_segments_category
            ON wall_segments(category_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_segments_merged
            ON wall_segments(is_merged, merged_into_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_merged_primary
            ON merged_segments(primary_segment_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_merged_secondary
            ON merged_segments(merged_segment_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_calc_details_project_batch
            ON calculated_centerline_details(project_id, batch_id)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_uncovered_project_batch
            ON uncovered_segments(project_id, batch_id)
        """)

        self.conn.commit()

        print("[OK] 資料表結構已建立")

    def _migrate_database(self):
        """資料庫遷移 - 為既有資料表新增欄位"""
        cursor = self.conn.cursor()

        # 檢查並新增 wall_categories 的新欄位
        try:
            cursor.execute("SELECT wall_thickness FROM wall_categories LIMIT 1")
        except sqlite3.OperationalError:
            cursor.execute("ALTER TABLE wall_categories ADD COLUMN wall_thickness REAL DEFAULT NULL")
            cursor.execute("ALTER TABLE wall_categories ADD COLUMN wall_thickness_tolerance REAL DEFAULT 1.0")
            print("[OK] 已新增 wall_categories.wall_thickness 欄位")

        # 檢查並新增 wall_segments 的新欄位
        try:
            cursor.execute("SELECT is_merged FROM wall_segments LIMIT 1")
        except sqlite3.OperationalError:
            cursor.execute("ALTER TABLE wall_segments ADD COLUMN is_merged INTEGER DEFAULT 0")
            cursor.execute("ALTER TABLE wall_segments ADD COLUMN merged_into_id INTEGER DEFAULT NULL")
            cursor.execute("ALTER TABLE wall_segments ADD COLUMN merge_excluded INTEGER DEFAULT 0")
            print("[OK] 已新增 wall_segments 合併相關欄位")

        # 檢查並新增 wall_segments 的平行群組欄位
        try:
            cursor.execute("SELECT parallel_group_id FROM wall_segments LIMIT 1")
        except sqlite3.OperationalError:
            cursor.execute("ALTER TABLE wall_segments ADD COLUMN parallel_group_id INTEGER DEFAULT NULL")
            cursor.execute("ALTER TABLE wall_segments ADD COLUMN is_overlap INTEGER DEFAULT 0")
            cursor.execute("ALTER TABLE wall_segments ADD COLUMN distance_to_primary REAL DEFAULT NULL")
            print("[OK] 已新增 wall_segments 平行群組相關欄位")

        # 檢查並新增 projects 的 insunits 欄位
        try:
            cursor.execute("SELECT insunits FROM projects LIMIT 1")
        except sqlite3.OperationalError:
            cursor.execute("ALTER TABLE projects ADD COLUMN insunits INTEGER DEFAULT 0")
            cursor.execute("ALTER TABLE projects ADD COLUMN coordinate_precision INTEGER DEFAULT 2")
            print("[OK] 已新增 projects.insunits 欄位")

        # 檢查並新增 wall_segments 的虛擬合併欄位
        try:
            cursor.execute("SELECT is_virtual_merged FROM wall_segments LIMIT 1")
        except sqlite3.OperationalError:
            cursor.execute("ALTER TABLE wall_segments ADD COLUMN is_virtual_merged INTEGER DEFAULT 0")
            cursor.execute("ALTER TABLE wall_segments ADD COLUMN source_segment_ids TEXT DEFAULT NULL")
            print("[OK] 已新增 wall_segments 虛擬合併相關欄位")

        # 檢查並新增 wall_segments 的多線段分解欄位
        try:
            cursor.execute("SELECT parent_entity_id FROM wall_segments LIMIT 1")
        except sqlite3.OperationalError:
            cursor.execute("ALTER TABLE wall_segments ADD COLUMN parent_entity_id TEXT DEFAULT NULL")
            cursor.execute("ALTER TABLE wall_segments ADD COLUMN line_index INTEGER DEFAULT NULL")
            print("[OK] 已新增 wall_segments 多線段分解相關欄位")

        # 檢查並新增 wall_segments 的交點分割欄位
        try:
            cursor.execute("SELECT is_split FROM wall_segments LIMIT 1")
        except sqlite3.OperationalError:
            cursor.execute("ALTER TABLE wall_segments ADD COLUMN is_split INTEGER DEFAULT 0")
            cursor.execute("ALTER TABLE wall_segments ADD COLUMN split_from_id INTEGER DEFAULT NULL")
            cursor.execute("ALTER TABLE wall_segments ADD COLUMN split_index INTEGER DEFAULT NULL")
            print("[OK] 已新增 wall_segments 交點分割相關欄位")

        self.conn.commit()

    # ==================== 專案管理 ====================
    
    def create_project(self, name: str, source_file: str = None, notes: str = None, insunits: int = 0) -> int:
        """建立新專案，回傳專案 ID

        Args:
            name: 專案名稱
            source_file: 來源檔案名稱
            notes: 備註
            insunits: DXF INSUNITS 值 (0=未指定, 4=mm, 5=cm, 6=m)
        """
        from app.business.precision_config import get_decimal_places
        precision = get_decimal_places(insunits)

        cursor = self.conn.cursor()
        cursor.execute(
            "INSERT INTO projects (name, source_file, notes, insunits, coordinate_precision) VALUES (?, ?, ?, ?, ?)",
            (name, source_file, notes, insunits, precision)
        )
        self.conn.commit()
        return cursor.lastrowid
    
    def get_project(self, project_id: int) -> Optional[dict]:
        """取得專案資訊"""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
        row = cursor.fetchone()
        return dict(row) if row else None
    
    def update_project(self, project_id: int, **kwargs) -> bool:
        """更新專案資訊"""
        allowed_fields = ['name', 'source_file', 'notes']
        updates = {k: v for k, v in kwargs.items() if k in allowed_fields and v is not None}
        if not updates:
            return False
        set_clause = ', '.join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [project_id]
        cursor = self.conn.cursor()
        cursor.execute(
            f"UPDATE projects SET {set_clause}, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            values
        )
        self.conn.commit()
        return cursor.rowcount > 0

    def list_projects(self) -> List[dict]:
        """列出所有專案"""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM projects ORDER BY updated_at DESC")
        return [dict(row) for row in cursor.fetchall()]

    # ==================== 結構物/棟別管理 ====================

    def add_building(self, project_id: int, code: str, name: str,
                     is_basement: bool = False, display_order: int = 0) -> int:
        """新增結構物/棟別"""
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO buildings
            (project_id, building_code, building_name, is_basement, display_order)
            VALUES (?, ?, ?, ?, ?)
        """, (project_id, code, name, 1 if is_basement else 0, display_order))
        self.conn.commit()
        return cursor.lastrowid

    def get_buildings(self, project_id: int) -> List[dict]:
        """取得專案的所有結構物/棟別"""
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM buildings WHERE project_id = ? ORDER BY display_order",
            (project_id,)
        )
        return [dict(row) for row in cursor.fetchall()]

    def update_building(self, building_id: int, **kwargs) -> bool:
        """更新結構物/棟別資訊"""
        allowed_fields = ['building_code', 'building_name', 'is_basement', 'display_order', 'notes']
        updates = {k: v for k, v in kwargs.items() if k in allowed_fields}

        if not updates:
            return False

        set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
        cursor = self.conn.cursor()
        cursor.execute(
            f"UPDATE buildings SET {set_clause} WHERE id = ?",
            (*updates.values(), building_id)
        )
        self.conn.commit()
        return cursor.rowcount > 0

    # ==================== 樓層管理 ====================

    def add_floor(self, building_id: int, code: str, name: str,
                  floor_level: int = None, is_combined: bool = False,
                  display_order: int = 0) -> int:
        """新增樓層"""
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO floors
            (building_id, floor_code, floor_name, floor_level, is_combined, display_order)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (building_id, code, name, floor_level, 1 if is_combined else 0, display_order))
        self.conn.commit()
        return cursor.lastrowid

    def get_floors(self, building_id: int) -> List[dict]:
        """取得棟別的所有樓層"""
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM floors WHERE building_id = ? ORDER BY display_order",
            (building_id,)
        )
        return [dict(row) for row in cursor.fetchall()]

    def get_all_floors_by_project(self, project_id: int) -> List[dict]:
        """取得專案的所有樓層（含棟別資訊）"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT f.*, b.building_code, b.building_name, b.is_basement
            FROM floors f
            JOIN buildings b ON f.building_id = b.id
            WHERE b.project_id = ?
            ORDER BY b.display_order, f.display_order
        """, (project_id,))
        return [dict(row) for row in cursor.fetchall()]

    def update_floor(self, floor_id: int, **kwargs) -> bool:
        """更新樓層資訊"""
        allowed_fields = ['floor_code', 'floor_name', 'floor_level', 'is_combined', 'display_order', 'notes']
        updates = {k: v for k, v in kwargs.items() if k in allowed_fields}

        if not updates:
            return False

        set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
        cursor = self.conn.cursor()
        cursor.execute(
            f"UPDATE floors SET {set_clause} WHERE id = ?",
            (*updates.values(), floor_id)
        )
        self.conn.commit()
        return cursor.rowcount > 0

    # ==================== 牆類型管理 ====================
    
    def add_wall_category(self, project_id: int, code: str, name: str, 
                          height_type: str = None, height_formula: str = None,
                          color: str = "#888888", line_weight: float = 1.0) -> int:
        """新增牆類型"""
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO wall_categories 
            (project_id, category_code, category_name, height_type, height_formula, color, line_weight)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (project_id, code, name, height_type, height_formula, color, line_weight))
        self.conn.commit()
        return cursor.lastrowid
    
    def get_categories(self, project_id: int) -> List[dict]:
        """取得專案的所有牆類型"""
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM wall_categories WHERE project_id = ? ORDER BY display_order",
            (project_id,)
        )
        return [dict(row) for row in cursor.fetchall()]
    
    def update_category(self, category_id: int, **kwargs) -> bool:
        """更新牆類型"""
        allowed_fields = ['category_code', 'category_name', 'height_type',
                         'height_formula', 'color', 'line_weight', 'display_order',
                         'wall_thickness', 'wall_thickness_tolerance']
        updates = {k: v for k, v in kwargs.items() if k in allowed_fields}

        if not updates:
            return False

        set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
        cursor = self.conn.cursor()
        cursor.execute(
            f"UPDATE wall_categories SET {set_clause} WHERE id = ?",
            (*updates.values(), category_id)
        )
        self.conn.commit()
        return cursor.rowcount > 0
    
    # ==================== 圖層對應管理 ====================
    
    def set_layer_mapping(self, project_id: int, dxf_layer: str, category_id: int = None):
        """設定或更新圖層對應"""
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO layer_mappings (project_id, dxf_layer_name, category_id)
            VALUES (?, ?, ?)
            ON CONFLICT(project_id, dxf_layer_name) 
            DO UPDATE SET category_id = excluded.category_id
        """, (project_id, dxf_layer, category_id))
        self.conn.commit()
    
    def get_layer_mappings(self, project_id: int) -> Dict[str, Optional[int]]:
        """取得圖層對應關係 (圖層名稱 → 類型ID)"""
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT dxf_layer_name, category_id FROM layer_mappings WHERE project_id = ?",
            (project_id,)
        )
        return {row['dxf_layer_name']: row['category_id'] for row in cursor.fetchall()}
    
    # ==================== 線段管理 ====================
    
    def import_segments(self, project_id: int, segments: List[dict], floor_id: int = None) -> int:
        """批次匯入線段資料（包含多線段分解後的單線段）"""
        cursor = self.conn.cursor()
        count = 0

        # 先取得圖層對應
        mappings = self.get_layer_mappings(project_id)

        for seg in segments:
            category_id = mappings.get(seg.get('layer'))
            vertices_json = json.dumps(seg.get('vertices')) if seg.get('vertices') else None
            parent_entity_id = seg.get('parent_entity_id')
            line_index = seg.get('line_index')

            try:
                cursor.execute("""
                    INSERT INTO wall_segments
                    (project_id, floor_id, segment_uid, dxf_layer, category_id, entity_type,
                     start_x, start_y, end_x, end_y, length, vertices_json,
                     parent_entity_id, line_index)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    project_id,
                    floor_id,
                    seg['id'],
                    seg['layer'],
                    category_id,
                    seg['entity_type'],
                    seg['start_point'][0],
                    seg['start_point'][1],
                    seg['end_point'][0],
                    seg['end_point'][1],
                    seg['length'],
                    vertices_json,
                    parent_entity_id,
                    line_index
                ))
                count += 1
            except sqlite3.IntegrityError:
                # 重複的線段 UID，跳過
                pass

        self.conn.commit()
        return count

    def insert_virtual_merged_segment(self, project_id: int, segment_data: dict, source_segment_ids: List[int]) -> int:
        """
        插入虛擬合併線段

        Args:
            project_id: 專案 ID
            segment_data: 線段資料，需包含:
                - layer: 圖層名稱
                - entity_type: 實體類型
                - start_point: (x, y) 起點
                - end_point: (x, y) 終點
                - length: 長度
                - vertices: 頂點列表（可選）
            source_segment_ids: 來源線段 ID 列表

        Returns:
            新插入的線段 ID
        """
        cursor = self.conn.cursor()

        # 生成唯一 UID
        segment_uid = f"merged_{project_id}_{len(source_segment_ids)}_{source_segment_ids[0]}"
        source_ids_json = json.dumps(source_segment_ids)
        vertices_json = json.dumps(segment_data.get('vertices')) if segment_data.get('vertices') else None

        # 取得圖層對應
        mappings = self.get_layer_mappings(project_id)
        category_id = mappings.get(segment_data.get('layer'))

        cursor.execute("""
            INSERT INTO wall_segments
            (project_id, segment_uid, dxf_layer, category_id, entity_type,
             start_x, start_y, end_x, end_y, length, vertices_json,
             is_virtual_merged, source_segment_ids)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
        """, (
            project_id,
            segment_uid,
            segment_data['layer'],
            category_id,
            segment_data.get('entity_type', 'MERGED'),
            segment_data['start_point'][0],
            segment_data['start_point'][1],
            segment_data['end_point'][0],
            segment_data['end_point'][1],
            segment_data['length'],
            vertices_json,
            source_ids_json
        ))

        self.conn.commit()
        return cursor.lastrowid

    def mark_segments_as_merged_into(self, segment_ids: List[int], merged_segment_id: int) -> int:
        """
        標記線段為已合併（合併到指定的虛擬合併線段）

        Args:
            segment_ids: 要標記的線段 ID 列表
            merged_segment_id: 合併到的虛擬線段 ID

        Returns:
            更新的記錄數
        """
        if not segment_ids:
            return 0

        cursor = self.conn.cursor()
        placeholders = ','.join('?' * len(segment_ids))
        cursor.execute(f"""
            UPDATE wall_segments
            SET is_merged = 1, merged_into_id = ?
            WHERE id IN ({placeholders})
        """, [merged_segment_id] + segment_ids)

        self.conn.commit()
        return cursor.rowcount

    def mark_segments_as_split(self, segment_ids: List[int]) -> int:
        """
        標記線段為已分割（原始線段將被隱藏）

        Args:
            segment_ids: 要標記的原始線段 ID 列表

        Returns:
            更新的記錄數
        """
        if not segment_ids:
            return 0

        cursor = self.conn.cursor()
        placeholders = ','.join('?' * len(segment_ids))
        cursor.execute(f"""
            UPDATE wall_segments
            SET is_split = 1
            WHERE id IN ({placeholders})
        """, segment_ids)

        self.conn.commit()
        return cursor.rowcount

    def insert_split_segments(self, project_id: int, segments: List[dict], 
                               parent_segment_id: int) -> List[int]:
        """
        插入分割後的子線段

        Args:
            project_id: 專案 ID
            segments: 分割後的線段列表，每個需包含:
                - start_x, start_y, end_x, end_y
                - length
                - layer
                - entity_type
            parent_segment_id: 來源線段 ID

        Returns:
            新插入的線段 ID 列表
        """
        cursor = self.conn.cursor()
        new_ids = []

        # 取得圖層對應
        mappings = self.get_layer_mappings(project_id)

        for i, seg in enumerate(segments):
            layer = seg.get('layer', seg.get('dxf_layer', ''))
            category_id = mappings.get(layer)

            # 生成唯一 UID
            segment_uid = f"split_{parent_segment_id}_{i}"

            try:
                cursor.execute("""
                    INSERT INTO wall_segments
                    (project_id, segment_uid, dxf_layer, category_id, entity_type,
                     start_x, start_y, end_x, end_y, length,
                     split_from_id, split_index)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    project_id,
                    segment_uid,
                    layer,
                    category_id,
                    seg.get('entity_type', 'LINE'),
                    seg['start_x'],
                    seg['start_y'],
                    seg['end_x'],
                    seg['end_y'],
                    seg['length'],
                    parent_segment_id,
                    i
                ))
                new_ids.append(cursor.lastrowid)
            except Exception as e:
                print(f"[!] 插入分割線段失敗: {e}")

        self.conn.commit()
        return new_ids

    def get_segments(self, project_id: int, category_id: int = None, exclude_merged: bool = True) -> List[dict]:
        """
        取得線段資料，可依類型篩選

        Args:
            project_id: 專案 ID
            category_id: 類型 ID 篩選（可選）
            exclude_merged: 是否排除已合併的原始線段（預設 True）
                - True: 只回傳未合併的原始線段 + 虛擬合併線段
                - False: 回傳所有線段
        """
        cursor = self.conn.cursor()

        # 基礎查詢
        base_query = """
            SELECT ws.*, wc.category_name, wc.color
            FROM wall_segments ws
            LEFT JOIN wall_categories wc ON ws.category_id = wc.id
            WHERE ws.project_id = ?
        """
        params = [project_id]

        # 排除已合併線段的條件
        if exclude_merged:
            # 排除 is_merged=1 的線段（已被合併到其他線段）
            # 但保留 is_virtual_merged=1 的線段（虛擬合併線段）
            base_query += " AND (ws.is_merged = 0 OR ws.is_merged IS NULL OR ws.is_virtual_merged = 1)"

        # 排除已分割的原始線段
        base_query += " AND (ws.is_split = 0 OR ws.is_split IS NULL)"

        # 類型篩選
        if category_id is not None:
            base_query += " AND ws.category_id = ?"
            params.append(category_id)

        cursor.execute(base_query, params)
        return [dict(row) for row in cursor.fetchall()]

    def get_segments_by_layers(self, project_id: int, layers: List[str], exclude_merged: bool = True) -> List[dict]:
        """
        取得指定圖層的線段資料

        Args:
            project_id: 專案 ID
            layers: 圖層名稱列表
            exclude_merged: 是否排除已合併的原始線段（預設 True）
                - True: 只回傳未合併的原始線段 + 虛擬合併線段
                - False: 回傳所有線段

        Returns:
            線段資料列表
        """
        if not layers:
            return []

        cursor = self.conn.cursor()

        # 建立圖層篩選的佔位符
        placeholders = ','.join('?' * len(layers))

        # 基礎查詢
        base_query = f"""
            SELECT ws.*, wc.category_name, wc.color
            FROM wall_segments ws
            LEFT JOIN wall_categories wc ON ws.category_id = wc.id
            WHERE ws.project_id = ? AND ws.dxf_layer IN ({placeholders})
        """
        params = [project_id] + list(layers)

        # 排除已合併線段的條件
        if exclude_merged:
            # 排除 is_merged=1 的線段（已被合併到其他線段）
            # 但保留 is_virtual_merged=1 的線段（虛擬合併線段）
            base_query += " AND (ws.is_merged = 0 OR ws.is_merged IS NULL OR ws.is_virtual_merged = 1)"

        # 排除已分割的原始線段
        base_query += " AND (ws.is_split = 0 OR ws.is_split IS NULL)"

        cursor.execute(base_query, params)
        return [dict(row) for row in cursor.fetchall()]

    def get_segments_by_ids(self, project_id: int, segment_ids: List[int]) -> List[dict]:
        """
        根據 ID 列表取得線段資料

        Args:
            project_id: 專案 ID
            segment_ids: 線段 ID 列表

        Returns:
            線段資料列表
        """
        if not segment_ids:
            return []

        cursor = self.conn.cursor()

        # Debug: 檢查該專案有多少線段
        # cursor.execute("SELECT COUNT(*) FROM wall_segments WHERE project_id = ?", (project_id,))
        # total_count = cursor.fetchone()[0]
        # print(f"[get_segments_by_ids] 專案 {project_id} 共有 {total_count} 條線段")

        # 避免 SQLite "too many SQL variables" 錯誤 (限制通常為 999 或 32766)
        # 我們分批查詢，每批 900 個
        CHUNK_SIZE = 900
        all_results = []
        
        # 移除重複 ID 以減少查詢量
        unique_ids = list(set(segment_ids))
        print(f"[get_segments_by_ids] 查詢 {len(unique_ids)} 個線段 (原始 {len(segment_ids)} 個)")

        for i in range(0, len(unique_ids), CHUNK_SIZE):
            chunk = unique_ids[i:i + CHUNK_SIZE]
            placeholders = ','.join('?' * len(chunk))
            
            cursor.execute(f"""
                SELECT ws.*, wc.category_name, wc.color
                FROM wall_segments ws
                LEFT JOIN wall_categories wc ON ws.category_id = wc.id
                WHERE ws.project_id = ? AND ws.id IN ({placeholders})
            """, [project_id] + chunk)
            
            all_results.extend([dict(row) for row in cursor.fetchall()])
            
        print(f"[get_segments_by_ids] 查詢結果: {len(all_results)} 條")
        return all_results
    
    def update_segment_category(self, segment_id: int, category_id: int, 
                                 record_history: bool = True) -> bool:
        """更新線段的分類"""
        cursor = self.conn.cursor()
        
        if record_history:
            # 記錄編輯歷史
            cursor.execute(
                "SELECT project_id, category_id FROM wall_segments WHERE id = ?", 
                (segment_id,)
            )
            row = cursor.fetchone()
            if row:
                cursor.execute("""
                    INSERT INTO edit_history (project_id, segment_id, action, old_value, new_value)
                    VALUES (?, ?, 'change_category', ?, ?)
                """, (row['project_id'], segment_id, str(row['category_id']), str(category_id)))
        
        cursor.execute("""
            UPDATE wall_segments 
            SET category_id = ?, is_modified = 1 
            WHERE id = ?
        """, (category_id, segment_id))
        
        self.conn.commit()
        return cursor.rowcount > 0
    
    # ==================== 統計查詢 ====================

    def get_summary(self, project_id: int, include_merged: bool = False) -> List[dict]:
        """
        取得專案的牆長度統計

        Args:
            project_id: 專案 ID
            include_merged: 是否包含已合併的線段（預設 False，排除已合併線段）
        """
        cursor = self.conn.cursor()

        if include_merged:
            # 包含所有線段
            cursor.execute("""
                SELECT
                    wc.id as category_id,
                    wc.category_code,
                    wc.category_name,
                    wc.color,
                    wc.height_type,
                    wc.height_formula,
                    wc.wall_thickness,
                    COUNT(ws.id) as segment_count,
                    COALESCE(SUM(ws.length), 0) as total_length
                FROM wall_categories wc
                LEFT JOIN wall_segments ws ON wc.id = ws.category_id AND ws.project_id = wc.project_id
                WHERE wc.project_id = ?
                GROUP BY wc.id
                ORDER BY wc.display_order
            """, (project_id,))
        else:
            # 排除已合併線段
            cursor.execute("""
                SELECT
                    wc.id as category_id,
                    wc.category_code,
                    wc.category_name,
                    wc.color,
                    wc.height_type,
                    wc.height_formula,
                    wc.wall_thickness,
                    COUNT(ws.id) as segment_count,
                    COALESCE(SUM(ws.length), 0) as total_length
                FROM wall_categories wc
                LEFT JOIN wall_segments ws ON wc.id = ws.category_id
                    AND ws.project_id = wc.project_id
                    AND (ws.is_merged = 0 OR ws.is_merged IS NULL)
                WHERE wc.project_id = ?
                GROUP BY wc.id
                ORDER BY wc.display_order
            """, (project_id,))

        return [dict(row) for row in cursor.fetchall()]
    
    def get_uncategorized_summary(self, project_id: int) -> dict:
        """取得未分類線段的統計"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT
                dxf_layer,
                COUNT(*) as segment_count,
                SUM(length) as total_length
            FROM wall_segments
            WHERE project_id = ? AND category_id IS NULL
            GROUP BY dxf_layer
        """, (project_id,))

        return [dict(row) for row in cursor.fetchall()]

    def get_summary_by_floor(self, project_id: int, floor_id: int) -> List[dict]:
        """取得指定樓層的牆長度統計"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT
                wc.id as category_id,
                wc.category_code,
                wc.category_name,
                wc.color,
                wc.height_type,
                wc.height_formula,
                COUNT(ws.id) as segment_count,
                COALESCE(SUM(ws.length), 0) as total_length
            FROM wall_categories wc
            LEFT JOIN wall_segments ws ON wc.id = ws.category_id AND ws.floor_id = ?
            WHERE wc.project_id = ?
            GROUP BY wc.id
            ORDER BY wc.display_order
        """, (floor_id, project_id))

        return [dict(row) for row in cursor.fetchall()]

    def get_summary_by_building(self, project_id: int, building_id: int) -> List[dict]:
        """取得指定棟別的牆長度統計（所有樓層合計）"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT
                wc.id as category_id,
                wc.category_code,
                wc.category_name,
                wc.color,
                wc.height_type,
                wc.height_formula,
                COUNT(ws.id) as segment_count,
                COALESCE(SUM(ws.length), 0) as total_length
            FROM wall_categories wc
            LEFT JOIN wall_segments ws ON wc.id = ws.category_id
            LEFT JOIN floors f ON ws.floor_id = f.id
            WHERE wc.project_id = ? AND f.building_id = ?
            GROUP BY wc.id
            ORDER BY wc.display_order
        """, (project_id, building_id))

        return [dict(row) for row in cursor.fetchall()]

    def get_full_hierarchy_summary(self, project_id: int) -> dict:
        """取得完整的分棟分樓層統計"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT
                b.id as building_id,
                b.building_code,
                b.building_name,
                b.is_basement,
                f.id as floor_id,
                f.floor_code,
                f.floor_name,
                wc.id as category_id,
                wc.category_code,
                wc.category_name,
                wc.color,
                COUNT(ws.id) as segment_count,
                COALESCE(SUM(ws.length), 0) as total_length
            FROM buildings b
            LEFT JOIN floors f ON b.id = f.building_id
            LEFT JOIN wall_segments ws ON f.id = ws.floor_id
            LEFT JOIN wall_categories wc ON ws.category_id = wc.id
            WHERE b.project_id = ?
            GROUP BY b.id, f.id, wc.id
            ORDER BY b.display_order, f.display_order, wc.display_order
        """, (project_id,))

        return [dict(row) for row in cursor.fetchall()]

    # ==================== 平行群組管理 ====================

    def save_parallel_group(self, project_id: int, group_data: dict) -> int:
        """
        儲存平行群組

        Args:
            project_id: 專案 ID
            group_data: 群組資料，需包含:
                - primary_segment_id: 主要線段 ID
                - is_overlap: 是否為重疊群組
                - min_distance: 最小距離
                - max_distance: 最大距離
                - members: 成員列表 [{'segment_id': int, 'distance_to_primary': float}, ...]

        Returns:
            群組 ID
        """
        cursor = self.conn.cursor()

        # 建立群組記錄
        cursor.execute("""
            INSERT INTO parallel_groups
            (project_id, is_overlap, primary_segment_id, member_count, min_distance, max_distance)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            project_id,
            1 if group_data.get('is_overlap', False) else 0,
            group_data['primary_segment_id'],
            len(group_data.get('members', [])),
            group_data.get('min_distance', 0),
            group_data.get('max_distance', 0)
        ))
        group_id = cursor.lastrowid

        # 建立成員記錄並更新 wall_segments
        for member in group_data.get('members', []):
            cursor.execute("""
                INSERT INTO parallel_group_members
                (group_id, segment_id, distance_to_primary)
                VALUES (?, ?, ?)
            """, (group_id, member['segment_id'], member.get('distance_to_primary', 0)))

            # 更新 wall_segments 的群組資訊
            cursor.execute("""
                UPDATE wall_segments
                SET parallel_group_id = ?,
                    is_overlap = ?,
                    distance_to_primary = ?
                WHERE id = ?
            """, (
                group_id,
                1 if group_data.get('is_overlap', False) else 0,
                member.get('distance_to_primary', 0),
                member['segment_id']
            ))

        self.conn.commit()
        return group_id

    def get_parallel_groups(self, project_id: int, overlap_only: bool = False) -> List[dict]:
        """
        取得專案的所有平行群組

        Args:
            project_id: 專案 ID
            overlap_only: 是否只取得重疊群組

        Returns:
            群組列表
        """
        cursor = self.conn.cursor()

        if overlap_only:
            cursor.execute("""
                SELECT pg.*, ws.dxf_layer as primary_layer, ws.length as primary_length
                FROM parallel_groups pg
                LEFT JOIN wall_segments ws ON pg.primary_segment_id = ws.id
                WHERE pg.project_id = ? AND pg.is_overlap = 1
                ORDER BY pg.id
            """, (project_id,))
        else:
            cursor.execute("""
                SELECT pg.*, ws.dxf_layer as primary_layer, ws.length as primary_length
                FROM parallel_groups pg
                LEFT JOIN wall_segments ws ON pg.primary_segment_id = ws.id
                WHERE pg.project_id = ?
                ORDER BY pg.id
            """, (project_id,))

        return [dict(row) for row in cursor.fetchall()]

    def get_parallel_group_detail(self, group_id: int) -> Optional[dict]:
        """
        取得平行群組詳細資訊（含所有成員）

        Args:
            group_id: 群組 ID

        Returns:
            群組詳細資訊，包含成員列表
        """
        cursor = self.conn.cursor()

        # 取得群組基本資訊
        cursor.execute("""
            SELECT pg.*, ws.dxf_layer as primary_layer, ws.length as primary_length
            FROM parallel_groups pg
            LEFT JOIN wall_segments ws ON pg.primary_segment_id = ws.id
            WHERE pg.id = ?
        """, (group_id,))
        row = cursor.fetchone()

        if not row:
            return None

        group = dict(row)

        # 取得成員列表
        cursor.execute("""
            SELECT pgm.*, ws.dxf_layer as layer, ws.length,
                   ws.start_x, ws.start_y, ws.end_x, ws.end_y
            FROM parallel_group_members pgm
            LEFT JOIN wall_segments ws ON pgm.segment_id = ws.id
            WHERE pgm.group_id = ?
            ORDER BY pgm.distance_to_primary
        """, (group_id,))

        group['members'] = [dict(m) for m in cursor.fetchall()]

        return group

    def get_overlap_groups_for_segment(self, segment_id: int) -> Optional[dict]:
        """
        取得線段所屬的重疊群組

        Args:
            segment_id: 線段 ID

        Returns:
            群組詳細資訊，如果線段不屬於任何群組則返回 None
        """
        cursor = self.conn.cursor()

        # 先取得線段的群組 ID
        cursor.execute("""
            SELECT parallel_group_id FROM wall_segments WHERE id = ?
        """, (segment_id,))
        row = cursor.fetchone()

        if not row or not row['parallel_group_id']:
            return None

        return self.get_parallel_group_detail(row['parallel_group_id'])

    def clear_parallel_groups(self, project_id: int) -> int:
        """
        清除專案的所有平行群組

        Args:
            project_id: 專案 ID

        Returns:
            刪除的群組數量
        """
        cursor = self.conn.cursor()

        # 先清除 wall_segments 的群組資訊
        cursor.execute("""
            UPDATE wall_segments
            SET parallel_group_id = NULL, is_overlap = 0, distance_to_primary = NULL
            WHERE project_id = ?
        """, (project_id,))

        # 取得要刪除的群組數量
        cursor.execute("""
            SELECT COUNT(*) FROM parallel_groups WHERE project_id = ?
        """, (project_id,))
        count = cursor.fetchone()[0]

        # 刪除群組（成員會因 ON DELETE CASCADE 自動刪除）
        cursor.execute("""
            DELETE FROM parallel_groups WHERE project_id = ?
        """, (project_id,))

        self.conn.commit()
        return count

    def get_parallel_group_statistics(self, project_id: int) -> dict:
        """
        取得平行群組統計資訊

        Args:
            project_id: 專案 ID

        Returns:
            統計資訊 dict
        """
        cursor = self.conn.cursor()

        # 總群組數
        cursor.execute("""
            SELECT COUNT(*) FROM parallel_groups WHERE project_id = ?
        """, (project_id,))
        total_groups = cursor.fetchone()[0]

        # 重疊群組數
        cursor.execute("""
            SELECT COUNT(*) FROM parallel_groups WHERE project_id = ? AND is_overlap = 1
        """, (project_id,))
        overlap_groups = cursor.fetchone()[0]

        # 涉及的線段數
        cursor.execute("""
            SELECT COUNT(DISTINCT segment_id)
            FROM parallel_group_members pgm
            JOIN parallel_groups pg ON pgm.group_id = pg.id
            WHERE pg.project_id = ?
        """, (project_id,))
        affected_segments = cursor.fetchone()[0]

        # 總線段數
        cursor.execute("""
            SELECT COUNT(*) FROM wall_segments WHERE project_id = ?
        """, (project_id,))
        total_segments = cursor.fetchone()[0]

        return {
            'total_groups': total_groups,
            'overlap_groups': overlap_groups,
            'normal_groups': total_groups - overlap_groups,
            'affected_segments': affected_segments,
            'total_segments': total_segments,
            'group_ratio': affected_segments / total_segments if total_segments > 0 else 0
        }

    # ==================== 共線合併管理 ====================

    def save_collinear_merge(self, project_id: int, merge_data: dict) -> int:
        """
        儲存共線合併記錄

        Args:
            project_id: 專案 ID
            merge_data: 合併資料，包含:
                - layer: 圖層名稱
                - source_segment_ids: 原始線段 ID 列表
                - original_total_length: 原始總長度
                - merged_length: 合併後長度
                - duplicate_length_removed: 移除的重複長度
                - merged_start: 合併後起點 (x, y)
                - merged_end: 合併後終點 (x, y)

        Returns:
            記錄 ID
        """
        cursor = self.conn.cursor()

        source_ids_json = json.dumps(merge_data.get('source_segment_ids', []))
        merged_start = merge_data.get('merged_start', (0, 0))
        merged_end = merge_data.get('merged_end', (0, 0))

        cursor.execute("""
            INSERT INTO collinear_merge_records
            (project_id, layer, source_segment_ids, original_total_length,
             merged_length, duplicate_length_removed,
             merged_start_x, merged_start_y, merged_end_x, merged_end_y)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            project_id,
            merge_data.get('layer', ''),
            source_ids_json,
            merge_data.get('original_total_length', 0),
            merge_data.get('merged_length', 0),
            merge_data.get('duplicate_length_removed', 0),
            merged_start[0] if merged_start else 0,
            merged_start[1] if merged_start else 0,
            merged_end[0] if merged_end else 0,
            merged_end[1] if merged_end else 0
        ))

        self.conn.commit()
        return cursor.lastrowid

    def get_collinear_merge_records(self, project_id: int) -> List[dict]:
        """
        取得專案的所有共線合併記錄

        Args:
            project_id: 專案 ID

        Returns:
            合併記錄列表
        """
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM collinear_merge_records
            WHERE project_id = ?
            ORDER BY created_at DESC
        """, (project_id,))

        records = []
        for row in cursor.fetchall():
            record = dict(row)
            # 解析 JSON 欄位
            record['source_segment_ids'] = json.loads(record.get('source_segment_ids', '[]'))
            records.append(record)

        return records

    def mark_segments_merged(self, segment_ids: List[int], merged_into_id: int = None) -> int:
        """
        標記線段為已合併

        Args:
            segment_ids: 要標記的線段 ID 列表
            merged_into_id: 合併到的目標線段 ID（可選）

        Returns:
            更新的記錄數
        """
        if not segment_ids:
            return 0

        cursor = self.conn.cursor()

        placeholders = ','.join('?' * len(segment_ids))
        cursor.execute(f"""
            UPDATE wall_segments
            SET is_merged = 1, merged_into_id = ?
            WHERE id IN ({placeholders})
        """, [merged_into_id] + segment_ids)

        self.conn.commit()
        return cursor.rowcount

    def restore_merged_segments(self, segment_ids: List[int]) -> int:
        """
        還原已合併的線段

        Args:
            segment_ids: 要還原的線段 ID 列表

        Returns:
            更新的記錄數
        """
        if not segment_ids:
            return 0

        cursor = self.conn.cursor()

        placeholders = ','.join('?' * len(segment_ids))
        cursor.execute(f"""
            UPDATE wall_segments
            SET is_merged = 0, merged_into_id = NULL
            WHERE id IN ({placeholders})
        """, segment_ids)

        self.conn.commit()
        return cursor.rowcount

    def delete_collinear_merge_record(self, record_id: int) -> bool:
        """
        刪除共線合併記錄

        Args:
            record_id: 記錄 ID

        Returns:
            是否成功刪除
        """
        cursor = self.conn.cursor()
        cursor.execute("""
            DELETE FROM collinear_merge_records WHERE id = ?
        """, (record_id,))
        self.conn.commit()
        return cursor.rowcount > 0

    def clear_collinear_merge_records(self, project_id: int) -> int:
        """
        清除專案的所有共線合併記錄

        Args:
            project_id: 專案 ID

        Returns:
            刪除的記錄數
        """
        cursor = self.conn.cursor()

        # 先取得記錄數
        cursor.execute("""
            SELECT COUNT(*) FROM collinear_merge_records WHERE project_id = ?
        """, (project_id,))
        count = cursor.fetchone()[0]

        # 刪除記錄
        cursor.execute("""
            DELETE FROM collinear_merge_records WHERE project_id = ?
        """, (project_id,))

        # 還原所有已合併的線段
        cursor.execute("""
            UPDATE wall_segments
            SET is_merged = 0, merged_into_id = NULL
            WHERE project_id = ? AND is_merged = 1
        """, (project_id,))

        self.conn.commit()
        return count

    # ==================== 中心線 CRUD 操作 ====================

    def save_centerlines(self, project_id: int, centerlines: List[dict]) -> List[int]:
        """
        儲存中心線資料

        Args:
            project_id: 專案 ID
            centerlines: 中心線資料列表，每個 dict 需包含:
                - source_segment_1_id, source_segment_2_id: 來源線段 ID
                - layer: 圖層名稱
                - wall_thickness: 牆厚度 (mm)
                - start_x, start_y, end_x, end_y: 座標
                - length: 長度
                - is_broken (optional): 是否被切斷
                - parent_centerline_id (optional): 原始中心線 ID

        Returns:
            新建立的中心線 ID 列表
        """
        cursor = self.conn.cursor()
        inserted_ids = []

        for cl in centerlines:
            cursor.execute("""
                INSERT INTO centerlines (
                    project_id, source_segment_1_id, source_segment_2_id,
                    layer, wall_thickness, start_x, start_y, end_x, end_y,
                    length, is_broken, parent_centerline_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                project_id,
                cl['source_segment_1_id'],
                cl['source_segment_2_id'],
                cl['layer'],
                cl['wall_thickness'],
                cl['start_x'],
                cl['start_y'],
                cl['end_x'],
                cl['end_y'],
                cl['length'],
                1 if cl.get('is_broken', False) else 0,
                cl.get('parent_centerline_id')
            ))
            inserted_ids.append(cursor.lastrowid)

        self.conn.commit()
        return inserted_ids

    def get_centerlines(self, project_id: int, layer: str = None) -> List[dict]:
        """
        取得專案的中心線資料

        Args:
            project_id: 專案 ID
            layer: 圖層篩選（可選）

        Returns:
            中心線資料列表
        """
        cursor = self.conn.cursor()

        if layer:
            cursor.execute("""
                SELECT id, project_id, source_segment_1_id, source_segment_2_id,
                       layer, wall_thickness, start_x, start_y, end_x, end_y,
                       length, is_broken, parent_centerline_id, created_at
                FROM centerlines
                WHERE project_id = ? AND layer = ?
                ORDER BY id
            """, (project_id, layer))
        else:
            cursor.execute("""
                SELECT id, project_id, source_segment_1_id, source_segment_2_id,
                       layer, wall_thickness, start_x, start_y, end_x, end_y,
                       length, is_broken, parent_centerline_id, created_at
                FROM centerlines
                WHERE project_id = ?
                ORDER BY id
            """, (project_id,))

        rows = cursor.fetchall()
        return [dict(row) for row in rows]

    def save_centerline_nodes(self, project_id: int, nodes: List[dict]) -> List[int]:
        """
        儲存中心線節點資料

        Args:
            project_id: 專案 ID
            nodes: 節點資料列表，每個 dict 需包含:
                - position_x, position_y: 座標
                - node_type: 節點類型 ('endpoint', 'intersection', 'wall_contact')
                - connected_centerlines (optional): 連接的中心線 ID 列表

        Returns:
            新建立的節點 ID 列表
        """
        cursor = self.conn.cursor()
        inserted_ids = []

        for node in nodes:
            # 插入節點
            cursor.execute("""
                INSERT INTO centerline_nodes (
                    project_id, position_x, position_y, node_type
                ) VALUES (?, ?, ?, ?)
            """, (
                project_id,
                node['position_x'],
                node['position_y'],
                node.get('node_type', 'intersection')
            ))
            node_id = cursor.lastrowid
            inserted_ids.append(node_id)

            # 插入節點-中心線關係
            connected = node.get('connected_centerlines', [])
            for cl_id in connected:
                cursor.execute("""
                    INSERT OR IGNORE INTO centerline_node_members (node_id, centerline_id)
                    VALUES (?, ?)
                """, (node_id, cl_id))

        self.conn.commit()
        return inserted_ids

    def get_centerline_nodes(self, project_id: int) -> List[dict]:
        """
        取得專案的中心線節點資料

        Args:
            project_id: 專案 ID

        Returns:
            節點資料列表（含連接的中心線）
        """
        cursor = self.conn.cursor()

        # 取得所有節點
        cursor.execute("""
            SELECT id, project_id, position_x, position_y, node_type, created_at
            FROM centerline_nodes
            WHERE project_id = ?
            ORDER BY id
        """, (project_id,))

        nodes = []
        for row in cursor.fetchall():
            node = dict(row)

            # 取得連接的中心線
            cursor.execute("""
                SELECT centerline_id FROM centerline_node_members
                WHERE node_id = ?
            """, (node['id'],))
            node['connected_centerlines'] = [r['centerline_id'] for r in cursor.fetchall()]

            nodes.append(node)

        return nodes

    def clear_centerlines(self, project_id: int) -> dict:
        """
        清除專案的所有中心線資料

        Args:
            project_id: 專案 ID

        Returns:
            刪除的記錄數統計
        """
        cursor = self.conn.cursor()

        # 取得刪除前的數量
        cursor.execute("SELECT COUNT(*) FROM centerlines WHERE project_id = ?", (project_id,))
        centerline_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM centerline_nodes WHERE project_id = ?", (project_id,))
        node_count = cursor.fetchone()[0]

        # 刪除節點-中心線關係（透過 CASCADE 會自動刪除，但確保清理）
        cursor.execute("""
            DELETE FROM centerline_node_members
            WHERE node_id IN (SELECT id FROM centerline_nodes WHERE project_id = ?)
        """, (project_id,))

        # 刪除節點
        cursor.execute("DELETE FROM centerline_nodes WHERE project_id = ?", (project_id,))

        # 刪除中心線
        cursor.execute("DELETE FROM centerlines WHERE project_id = ?", (project_id,))

        self.conn.commit()

        return {
            'centerlines_deleted': centerline_count,
            'nodes_deleted': node_count
        }

    def get_centerline_summary(self, project_id: int) -> dict:
        """
        取得中心線統計摘要

        Args:
            project_id: 專案 ID

        Returns:
            統計資料 dict
        """
        cursor = self.conn.cursor()

        # 總數和總長度
        cursor.execute("""
            SELECT COUNT(*) as count, COALESCE(SUM(length), 0) as total_length
            FROM centerlines
            WHERE project_id = ?
        """, (project_id,))
        row = cursor.fetchone()
        total_count = row['count']
        total_length = row['total_length']

        # 按牆厚度分組統計
        cursor.execute("""
            SELECT wall_thickness, COUNT(*) as count, SUM(length) as total_length
            FROM centerlines
            WHERE project_id = ?
            GROUP BY wall_thickness
            ORDER BY wall_thickness
        """, (project_id,))

        by_thickness = []
        for row in cursor.fetchall():
            by_thickness.append({
                'thickness_mm': row['wall_thickness'],
                'thickness_cm': row['wall_thickness'] / 10,
                'count': row['count'],
                'total_length': row['total_length'],
                'total_length_m': row['total_length'] / 1000
            })

        # 按圖層分組統計
        cursor.execute("""
            SELECT layer, COUNT(*) as count, SUM(length) as total_length
            FROM centerlines
            WHERE project_id = ?
            GROUP BY layer
            ORDER BY layer
        """, (project_id,))

        by_layer = []
        for row in cursor.fetchall():
            by_layer.append({
                'layer': row['layer'],
                'count': row['count'],
                'total_length': row['total_length'],
                'total_length_m': row['total_length'] / 1000
            })

        # 節點統計
        cursor.execute("""
            SELECT node_type, COUNT(*) as count
            FROM centerline_nodes
            WHERE project_id = ?
            GROUP BY node_type
        """, (project_id,))

        node_stats = {}
        for row in cursor.fetchall():
            node_stats[row['node_type']] = row['count']

        return {
            'total_centerlines': total_count,
            'total_length': total_length,
            'total_length_m': total_length / 1000 if total_length else 0,
            'by_thickness': by_thickness,
            'by_layer': by_layer,
            'node_stats': node_stats
        }

    # ==================== 計算結果管理 ====================

    def save_calculation_batch(
        self, 
        project_id: int, 
        batch_id: str,
        centerlines: List[dict],
        uncovered_segments: List[dict],
        summary: dict,
        insunits: int = 0
    ) -> int:
        """
        儲存「計算物件」的結果

        Args:
            project_id: 專案 ID
            batch_id: 批次 ID（唯一識別此次計算）
            centerlines: 中心線列表
            uncovered_segments: 未配對線段列表
            summary: 統計摘要
            insunits: 單位設定

        Returns:
            批次記錄 ID
        """
        cursor = self.conn.cursor()

        # 1. 儲存批次記錄
        cursor.execute("""
            INSERT OR REPLACE INTO calculation_batches
            (project_id, batch_id, segment_count, centerline_count, total_length,
             uncovered_count, uncovered_length, insunits)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            project_id,
            batch_id,
            summary.get('total_segments', 0),
            summary.get('centerlines', 0),
            summary.get('centerline_length', 0),
            summary.get('uncovered_count', 0),
            summary.get('uncovered_length', 0),
            insunits
        ))
        batch_record_id = cursor.lastrowid

        # 2. 儲存中心線詳情
        for cl in centerlines:
            pairing_info = json.dumps(cl.get('pairing')) if cl.get('pairing') else None
            cursor.execute("""
                INSERT INTO calculated_centerline_details
                (batch_id, project_id, source_segment_1_id, source_segment_2_id,
                 layer, wall_thickness, start_x, start_y, end_x, end_y, length, pairing_info)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                batch_id,
                project_id,
                cl.get('source_segment_1_id', 0),
                cl.get('source_segment_2_id', 0),
                cl.get('layer', ''),
                cl.get('wall_thickness', 0),
                cl.get('start_x', 0),
                cl.get('start_y', 0),
                cl.get('end_x', 0),
                cl.get('end_y', 0),
                cl.get('length', 0),
                pairing_info
            ))

        # 3. 儲存未配對線段
        for seg in uncovered_segments:
            cursor.execute("""
                INSERT INTO uncovered_segments
                (batch_id, project_id, segment_id, layer, length,
                 start_x, start_y, end_x, end_y)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                batch_id,
                project_id,
                seg.get('id', 0),
                seg.get('layer', seg.get('dxf_layer', '')),
                seg.get('length', 0),
                seg.get('start_x', 0),
                seg.get('start_y', 0),
                seg.get('end_x', 0),
                seg.get('end_y', 0)
            ))

        # 4. 標記這些線段為已計算（更新 wall_segments）
        segment_ids = set()
        for cl in centerlines:
            if cl.get('source_segment_1_id'):
                segment_ids.add(cl['source_segment_1_id'])
            if cl.get('source_segment_2_id'):
                segment_ids.add(cl['source_segment_2_id'])
        for seg in uncovered_segments:
            if seg.get('id'):
                segment_ids.add(seg['id'])

        if segment_ids:
            # 將這些線段的計算批次 ID 記錄到 calculated_centerlines 表
            for seg_id in segment_ids:
                try:
                    cursor.execute("""
                        INSERT OR REPLACE INTO calculated_centerlines
                        (project_id, segment_id, source_segment_1_id, source_segment_2_id,
                         layer, wall_thickness, start_x, start_y, end_x, end_y, length,
                         calculation_batch_id, is_confirmed)
                        VALUES (?, ?, 0, 0, '', 0, 0, 0, 0, 0, 0, ?, 0)
                    """, (project_id, seg_id, batch_id))
                except Exception as e:
                    print(f"[!] 儲存計算結果失敗 (segment_id={seg_id}): {e}")

        self.conn.commit()
        print(f"[OK] 已儲存計算批次 {batch_id}: {len(centerlines)} 條中心線, {len(uncovered_segments)} 條未配對線段")
        return batch_record_id

    def get_calculation_batches(self, project_id: int) -> List[dict]:
        """取得專案的所有計算批次"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM calculation_batches
            WHERE project_id = ?
            ORDER BY created_at DESC
        """, (project_id,))
        return [dict(row) for row in cursor.fetchall()]

    def get_calculated_centerlines_by_batch(self, project_id: int, batch_id: str) -> List[dict]:
        """取得指定批次的中心線詳情"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM calculated_centerline_details
            WHERE project_id = ? AND batch_id = ?
        """, (project_id, batch_id))
        return [dict(row) for row in cursor.fetchall()]

    def get_uncovered_segments_by_batch(self, project_id: int, batch_id: str) -> List[dict]:
        """取得指定批次的未配對線段"""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT * FROM uncovered_segments
            WHERE project_id = ? AND batch_id = ?
        """, (project_id, batch_id))
        return [dict(row) for row in cursor.fetchall()]

    def get_calculated_segments_in_selection(self, project_id: int, segment_ids: List[int]) -> dict:
        """
        檢查選取的線段中，有多少已經被計算過
        
        修改：直接查詢 calculated_centerline_details 和 uncovered_segments 表，
        而不是依賴 calculated_centerlines 關聯表，確保準確性。

        Args:
            project_id: 專案 ID
            segment_ids: 要檢查的線段 ID 列表

        Returns:
            {
                'calculated': [已計算的線段 ID 列表],
                'not_calculated': [未計算的線段 ID 列表],
                'batches': {batch_id: [線段 ID 列表]}
            }
        """
        if not segment_ids:
            return {'calculated': [], 'not_calculated': [], 'batches': {}}

        cursor = self.conn.cursor()
        placeholders = ','.join('?' * len(segment_ids))
        params = [project_id] + list(segment_ids)
        
        calculated_ids = set()
        batches = {} # batch_id -> [segment_ids]

        try:
            # 1. 查 Source 1 (中心線)
            cursor.execute(f"""
                SELECT source_segment_1_id, batch_id
                FROM calculated_centerline_details
                WHERE project_id = ? AND source_segment_1_id IN ({placeholders})
            """, params)
            for r in cursor.fetchall():
                sid, bid = r[0], r[1]
                calculated_ids.add(sid)
                if bid not in batches: batches[bid] = []
                batches[bid].append(sid)

            # 2. 查 Source 2 (中心線)
            cursor.execute(f"""
                SELECT source_segment_2_id, batch_id
                FROM calculated_centerline_details
                WHERE project_id = ? AND source_segment_2_id IN ({placeholders})
            """, params)
            for r in cursor.fetchall():
                sid, bid = r[0], r[1]
                calculated_ids.add(sid)
                if bid not in batches: batches[bid] = []
                batches[bid].append(sid)

            # 3. 查 Uncovered Segments (未配對線段)
            cursor.execute(f"""
                SELECT segment_id, batch_id
                FROM uncovered_segments
                WHERE project_id = ? AND segment_id IN ({placeholders})
            """, params)
            for r in cursor.fetchall():
                sid, bid = r[0], r[1]
                calculated_ids.add(sid)
                if bid not in batches: batches[bid] = []
                batches[bid].append(sid)
        except Exception as e:
            print(f"[CheckCalculated] 查詢失敗: {e}")
            # 如果出錯，回退到空結果，避免崩潰
            return {'calculated': [], 'not_calculated': segment_ids, 'batches': {}}

        not_calculated_ids = [sid for sid in segment_ids if sid not in calculated_ids]

        return {
            'calculated': list(calculated_ids),
            'not_calculated': not_calculated_ids,
            'batches': batches
        }

    def get_centerlines_for_statistics(self, project_id: int, segment_ids: List[int]) -> dict:
        """
        取得選取線段的已計算中心線數據，用於「統計」功能

        Args:
            project_id: 專案 ID
            segment_ids: 選取的線段 ID 列表

        Returns:
            統計所需的中心線和未配對線段數據
        """
        # 先找出這些線段對應的計算批次
        calc_info = self.get_calculated_segments_in_selection(project_id, segment_ids)

        if not calc_info['batches']:
            return {
                'success': False,
                'error': '選取的線段尚未計算，請先按「計算物件」',
                'not_calculated_count': len(segment_ids)
            }

        cursor = self.conn.cursor()
        
        # 收集所有相關批次的中心線
        all_centerlines = []
        all_uncovered = []
        segment_ids_set = set(segment_ids)

        for batch_id, batch_segment_ids in calc_info['batches'].items():
            # 取得該批次的中心線（只取涉及選取線段的）
            centerlines = self.get_calculated_centerlines_by_batch(project_id, batch_id)
            for cl in centerlines:
                # 只包含選取線段相關的中心線
                if (cl['source_segment_1_id'] in segment_ids_set or 
                    cl['source_segment_2_id'] in segment_ids_set):
                    all_centerlines.append(cl)

            # 取得該批次的未配對線段（只取涉及選取線段的）
            uncovered = self.get_uncovered_segments_by_batch(project_id, batch_id)
            for seg in uncovered:
                if seg['segment_id'] in segment_ids_set:
                    all_uncovered.append(seg)

        # 計算統計摘要
        total_centerline_length = sum(cl['length'] for cl in all_centerlines)
        total_uncovered_length = sum(seg['length'] for seg in all_uncovered)

        # 按圖層分組
        by_layer = {}
        for cl in all_centerlines:
            layer = cl['layer']
            if layer not in by_layer:
                by_layer[layer] = {
                    'layer': layer,
                    'centerline_count': 0,
                    'centerline_length': 0,
                    'uncovered_count': 0,
                    'uncovered_length': 0
                }
            by_layer[layer]['centerline_count'] += 1
            by_layer[layer]['centerline_length'] += cl['length']

        for seg in all_uncovered:
            layer = seg['layer']
            if layer not in by_layer:
                by_layer[layer] = {
                    'layer': layer,
                    'centerline_count': 0,
                    'centerline_length': 0,
                    'uncovered_count': 0,
                    'uncovered_length': 0
                }
            by_layer[layer]['uncovered_count'] += 1
            by_layer[layer]['uncovered_length'] += seg['length']

        return {
            'success': True,
            'summary': {
                'total_segments': len(segment_ids),
                'calculated_segments': len(calc_info['calculated']),
                'not_calculated_segments': len(calc_info['not_calculated']),
                'centerlines': len(all_centerlines),
                'centerline_length': total_centerline_length,
                'uncovered_count': len(all_uncovered),
                'uncovered_length': total_uncovered_length
            },
            'centerlines': all_centerlines,
            'uncovered_segments': all_uncovered,
            'by_layer': list(by_layer.values()),
            'not_calculated_ids': calc_info['not_calculated']
        }

    def get_all_calculated_results(self, project_id: int) -> dict:
        """
        取得專案中所有已計算的結果（用於全域顯示）

        Returns:
            {
                'centerlines': [...],
                'uncovered_segments': [...]
            }
        """
        cursor = self.conn.cursor()

        # 取得所有計算過的中心線
        cursor.execute("""
            SELECT 
                id, batch_id, project_id, source_segment_1_id, source_segment_2_id,
                layer, wall_thickness, start_x, start_y, end_x, end_y, length, pairing_info
            FROM calculated_centerline_details
            WHERE project_id = ?
        """, (project_id,))
        centerlines = [dict(row) for row in cursor.fetchall()]

        # 解析 pairing_info
        for cl in centerlines:
            if cl.get('pairing_info'):
                try:
                    cl['pairing'] = json.loads(cl['pairing_info'])
                except (json.JSONDecodeError, TypeError, ValueError):
                    cl['pairing'] = None

        # 取得所有未配對線段
        cursor.execute("""
            SELECT 
                id, batch_id, project_id, segment_id, layer, length,
                start_x, start_y, end_x, end_y
            FROM uncovered_segments
            WHERE project_id = ?
        """, (project_id,))
        uncovered = [dict(row) for row in cursor.fetchall()]

        return {
            'centerlines': centerlines,
            'uncovered_segments': uncovered
        }

    def get_raw_centerlines_for_statistics(self, project_id: int, segment_ids: List[int]) -> List[dict]:
        """
        取得選取線段相關的原始中心線數據（用於統計前的合併處理）

        Args:
            project_id: 專案 ID
            segment_ids: 選取的線段 ID 列表

        Returns:
            中心線列表（未合併）
        """
        if not segment_ids:
            return []

        # 先找出這些線段對應的計算批次
        calc_info = self.get_calculated_segments_in_selection(project_id, segment_ids)
        
        if not calc_info['batches']:
            return []

        cursor = self.conn.cursor()
        all_centerlines = []
        segment_ids_set = set(segment_ids)

        # 收集所有相關批次的中心線
        for batch_id in calc_info['batches'].keys():
            cursor.execute("""
                SELECT * FROM calculated_centerline_details
                WHERE project_id = ? AND batch_id = ?
            """, (project_id, batch_id))
            
            for row in cursor.fetchall():
                cl = dict(row)
                # 只包含選取線段相關的中心線
                if (cl['source_segment_1_id'] in segment_ids_set or 
                    cl['source_segment_2_id'] in segment_ids_set):
                    
                    # 補上 id 欄位如果沒有的話（雖然這個表有 id，但以防萬一）
                    if 'id' not in cl:
                        cl['id'] = row['id'] if 'id' in row.keys() else 0
                        
                    all_centerlines.append(cl)

        return all_centerlines

    def get_raw_uncovered_for_statistics(self, project_id: int, segment_ids: List[int]) -> List[dict]:
        """
        取得選取線段相關的原始未配對線段（用於統計前的合併處理）
        """
        if not segment_ids:
            return []

        calc_info = self.get_calculated_segments_in_selection(project_id, segment_ids)
        if not calc_info['batches']:
            return []

        cursor = self.conn.cursor()
        all_uncovered = []
        segment_ids_set = set(segment_ids)

        for batch_id in calc_info['batches'].keys():
            cursor.execute("""
                SELECT * FROM uncovered_segments
                WHERE project_id = ? AND batch_id = ?
            """, (project_id, batch_id))
            
            for row in cursor.fetchall():
                seg = dict(row)
                if seg['segment_id'] in segment_ids_set:
                    # 為了統一格式，加上 id
                    if 'id' not in seg:
                        seg['id'] = row['id']
                    all_uncovered.append(seg)

        return all_uncovered

    def clear_calculation_batch(self, project_id: int, batch_id: str) -> bool:
        """
        清除指定的計算批次

        Args:
            project_id: 專案 ID
            batch_id: 批次 ID

        Returns:
            是否成功
        """
        cursor = self.conn.cursor()

        # 刪除中心線詳情
        cursor.execute("""
            DELETE FROM calculated_centerline_details
            WHERE project_id = ? AND batch_id = ?
        """, (project_id, batch_id))

        # 刪除未配對線段
        cursor.execute("""
            DELETE FROM uncovered_segments
            WHERE project_id = ? AND batch_id = ?
        """, (project_id, batch_id))

        # 刪除線段的計算記錄
        cursor.execute("""
            DELETE FROM calculated_centerlines
            WHERE project_id = ? AND calculation_batch_id = ?
        """, (project_id, batch_id))

        # 刪除批次記錄
        cursor.execute("""
            DELETE FROM calculation_batches
            WHERE project_id = ? AND batch_id = ?
        """, (project_id, batch_id))

        self.conn.commit()
        return True

    def close(self):
        """關閉資料庫連線"""
        if self.conn:
            self.conn.close()
            print("[OK] 資料庫連線已關閉")


def demo():
    """示範資料庫操作流程"""
    import json
    
    # 初始化資料庫
    db = DatabaseManager("/home/claude/wall-quantity-calculator/wall_calculator.db")
    
    # 建立專案
    project_id = db.create_project(
        name="示範專案 - 住宅大樓 A 棟",
        source_file="sample_floor_plan.dxf",
        notes="這是一個示範專案"
    )
    print(f"\n[OK] 已建立專案 ID: {project_id}")
    
    # 建立牆類型
    categories = [
        ("EXT", "外牆", "樓高-梁深", "floor_height - beam_depth", "#E74C3C"),
        ("INT", "內牆", "樓高-梁深", "floor_height - beam_depth", "#F1C40F"),
        ("RC", "RC牆", "同樓高", "floor_height", "#1ABC9C"),
        ("PART", "輕隔間", "樓高-梁深", "floor_height - beam_depth", "#2ECC71"),
        ("BALC", "陽台牆", "1.2m", "1200", "#9B59B6"),
        ("WATER", "水箱牆", "依設計", "custom", "#3498DB"),
        ("PARAPET", "女兒牆", "1.5m", "1500", "#E67E22"),
    ]
    
    category_ids = {}
    for code, name, height_type, formula, color in categories:
        cat_id = db.add_wall_category(
            project_id, code, name, height_type, formula, color
        )
        category_ids[f"A-WALL-{code}"] = cat_id
    
    print(f"[OK] 已建立 {len(categories)} 個牆類型")

    # 設定圖層對應
    for layer_name, cat_id in category_ids.items():
        db.set_layer_mapping(project_id, layer_name, cat_id)

    print("[OK] 已設定圖層對應")

    # 載入解析後的 JSON 資料
    with open("/home/claude/wall-quantity-calculator/parsed_data.json", 'r') as f:
        parsed_data = json.load(f)

    # 匯入線段
    count = db.import_segments(project_id, parsed_data['segments'])
    print(f"[OK] 已匯入 {count} 條線段")
    
    # 輸出統計
    print("\n" + "=" * 60)
    print("牆長度統計（按類型）")
    print("=" * 60)
    
    for row in db.get_summary(project_id):
        length_m = row['total_length'] / 1000
        print(f"\n{row['category_name']} ({row['category_code']}):")
        print(f"  線段數: {row['segment_count']}")
        print(f"  總長度: {row['total_length']:.2f} mm ({length_m:.2f} m)")
        print(f"  高度類型: {row['height_type']}")
        print(f"  高度公式: {row['height_formula']}")
    
    # 檢查未分類
    uncategorized = db.get_uncategorized_summary(project_id)
    if uncategorized:
        print("\n[WARNING] Uncategorized segments:")
        for row in uncategorized:
            print(f"  {row['dxf_layer']}: {row['segment_count']} 條")
    
    print("\n" + "=" * 60)
    
    db.close()


if __name__ == "__main__":
    demo()
