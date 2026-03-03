"""
Flask API Backend for Wall Quantity Calculator
提供 RESTful API 供前端使用
"""
from flask import Flask, request, jsonify, send_from_directory, send_file
from flask_cors import CORS
from werkzeug.utils import secure_filename
import builtins
import os
import sys
import json
import re
import io
import zipfile

# Add project root to Python path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))
sys.path.insert(0, project_root)

from app.data.database import DatabaseManager
from app.input.dxf_parser import DXFParser

from app.business.wall_merger import WallMerger, CenterlineCalculator, parallel_groups_to_dict
from app.business.geometry_utils import find_collinear_groups_by_layer, merge_collinear_chain
from app.input.e2k_parser import E2KParser


def safe_print(*args, **kwargs):
    """Best-effort print: never let stdout/stderr errors break API requests."""
    try:
        builtins.print(*args, **kwargs)
    except (BrokenPipeError, OSError, ValueError, UnicodeError):
        pass


# Keep existing print-based diagnostics, but prevent print failures from causing 500s.
print = safe_print


# Load configuration
config_path = os.path.join(project_root, 'config', 'config.json')
with open(config_path, 'r', encoding='utf-8') as f:
    config = json.load(f)

app = Flask(__name__,
            static_folder=os.path.join(project_root, config['paths']['static_folder']),
            static_url_path='')
CORS(app)

# 設定 (從 config.json 載入)
UPLOAD_FOLDER = os.path.join(project_root, config['paths']['upload_folder'])
DB_PATH = os.path.join(project_root, config['paths']['database'])
ALLOWED_EXTENSIONS = set(config['file_upload']['allowed_extensions'])
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = config['app']['max_content_length_mb'] * 1024 * 1024

# 印出配置確認（方便除錯）
print(f"[Config] MAX_CONTENT_LENGTH: {config['app']['max_content_length_mb']} MB")
print(f"[Config] UPLOAD_FOLDER: {UPLOAD_FOLDER}")


# ==================== 錯誤處理器 ====================

@app.errorhandler(413)
def request_entity_too_large(error):
    """處理檔案過大錯誤"""
    max_mb = config['app']['max_content_length_mb']
    return jsonify({
        "success": False,
        "error": f"檔案過大，最大允許 {max_mb} MB。請嘗試分割 DXF 檔案或聯繫管理員調整限制。"
    }), 413


# 資料庫實例
db = DatabaseManager(DB_PATH)

# 牆體合併處理器
merger = WallMerger(db)

# 中心線計算器
centerline_calculator = CenterlineCalculator(db)

# 統計計算進度追蹤 (project_id -> progress_info)
stats_progress = {}

# E2K 結構圖 session 儲存 (e2k_id -> {'parser': E2KParser, 'filename': str})
e2k_sessions = {}
e2k_id_counter = 0

@app.errorhandler(500)
def handle_500_error(e):
    import traceback
    # 取得原始異常（如果有的話）
    original = getattr(e, 'original_exception', None) or e
    error_msg = str(original)
    tb = traceback.format_exception(type(original), original, original.__traceback__)
    tb_str = ''.join(tb)
    print(f"[500 ERROR] {error_msg}", flush=True)
    print(f"[500 TRACEBACK]\n{tb_str}", flush=True)
    return jsonify({
        'success': False,
        'error': f'伺服器內部錯誤: {error_msg}'
    }), 500

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# ==================== 靜態頁面 ====================

@app.route('/')
def index():
    # 返回 static 目錄下的 index.html
    return send_from_directory(app.static_folder, 'index.html')


# ==================== 專案 API ====================

@app.route('/api/projects', methods=['GET'])
def list_projects():
    """列出所有專案"""
    projects = db.list_projects()
    return jsonify({"success": True, "data": projects})


@app.route('/api/projects', methods=['POST'])
def create_project():
    """建立新專案"""
    data = request.json
    project_id = db.create_project(
        name=data.get('name', '未命名專案'),
        source_file=data.get('source_file'),
        notes=data.get('notes')
    )
    return jsonify({"success": True, "project_id": project_id})


@app.route('/api/projects/<int:project_id>', methods=['PUT'])
def update_project(project_id):
    """更新專案資訊"""
    data = request.json
    success = db.update_project(project_id, **data)
    return jsonify({"success": success})


@app.route('/api/projects/<int:project_id>', methods=['GET'])
def get_project(project_id):
    """取得專案詳細資訊"""
    project = db.get_project(project_id)
    if not project:
        return jsonify({"success": False, "error": "專案不存在"}), 404
    
    # 同時回傳統計資料
    summary = db.get_summary(project_id)
    uncategorized = db.get_uncategorized_summary(project_id)
    
    return jsonify({
        "success": True,
        "data": {
            "project": project,
            "summary": summary,
            "uncategorized": uncategorized
        }
    })


# ==================== 檔案上傳與解析 ====================

@app.route('/api/upload', methods=['POST'])
def upload_file():
    """上傳 DXF 檔案"""
    if 'file' not in request.files:
        return jsonify({"success": False, "error": "沒有選擇檔案"}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({"success": False, "error": "沒有選擇檔案"}), 400

    if not allowed_file(file.filename):
        return jsonify({"success": False, "error": "不支援的檔案格式"}), 400

    # secure_filename 會移除中文字元，改用自訂安全化邏輯
    filename = secure_filename(file.filename)
    if not filename or '.' not in filename:
        # secure_filename 去掉了所有中文字元和副檔名，使用時間戳作為檔名
        import time
        ext = file.filename.rsplit('.', 1)[1].lower() if '.' in file.filename else 'dxf'
        filename = f"upload_{int(time.time())}.{ext}"
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)

    return jsonify({
        "success": True,
        "filename": filename,
        "filepath": filepath
    })


@app.route('/api/parse-local', methods=['POST'])
def parse_local_dxf():
    """
    直接解析本地 DXF 檔案（不需上傳）
    
    用於繞過 HTTP 上傳大小限制，適合 90MB+ 的大型 DXF 檔案。
    前端直接傳入本地檔案路徑即可解析。
    
    Request Body:
        {
            "filepath": "C:/path/to/large_file.dxf",
            "project_name": "專案名稱"
        }
    
    Returns:
        與 /api/parse 相同的回應格式
    """
    import time
    
    data = request.json
    filepath = data.get('filepath')
    project_name = data.get('project_name', '未命名專案')
    
    if not filepath:
        return jsonify({"success": False, "error": "請提供檔案路徑"}), 400
    
    # 清理路徑（移除首尾空格和引號）
    original_filepath = filepath
    filepath = filepath.strip().strip('"').strip("'")
    
    # 移除 Unicode 雙向控制字元（從 Windows 檔案總管複製時可能包含）
    # 這些不可見字元包括：U+202A (LRE), U+202B (RLE), U+202C (PDF), U+202D (LRO), U+202E (RLO)
    filepath = re.sub(r'[\u202A-\u202E\u200E\u200F\u061C]', '', filepath)
    
    # 正規化路徑（自動處理 Windows/Unix 路徑分隔符，支援中文路徑）
    filepath = os.path.normpath(filepath)
    
    # 除錯輸出
    if original_filepath != filepath:
        print(f"[parse-local] 原始路徑: {repr(original_filepath)}")
        print(f"[parse-local] 清理後路徑: {repr(filepath)}")
    print(f"[parse-local] 收到路徑: {filepath}")
    
    # 檢查檔案是否存在
    if not os.path.exists(filepath):
        print(f"[parse-local] 檔案不存在: {filepath}")
        return jsonify({"success": False, "error": f"檔案不存在: {filepath}"}), 400
    
    # 檢查副檔名（使用 os.path.splitext 更可靠）
    _, ext = os.path.splitext(filepath)
    if ext.lower() not in ('.dxf', '.dwg'):
        return jsonify({
            "success": False, 
            "error": f"不支援的檔案格式 '{ext}'，請選擇 DXF 或 DWG 檔案"
        }), 400
    
    file_size_mb = os.path.getsize(filepath) / 1024 / 1024
    print(f"[parse-local] 解析本地檔案: {filepath} ({file_size_mb:.1f} MB)")
    
    # 使用輕量級模式解析大檔案
    large_file_threshold_mb = config.get('performance', {}).get('large_file_threshold_mb', 30)
    
    start_time = time.time()
    parser = DXFParser(filepath)
    
    if file_size_mb > large_file_threshold_mb:
        print(f"[parse-local] 檔案 {file_size_mb:.1f} MB > {large_file_threshold_mb} MB，使用輕量級模式")
        if not parser.load_lightweight():
            print("[parse-local] 輕量級模式失敗，嘗試完整載入...")
            if not parser.load():
                return jsonify({"success": False, "error": "無法解析 DXF 檔案"}), 400
            layers = parser.extract_layers()
        else:
            layers = parser.layers
    else:
        print(f"[parse-local] 檔案 {file_size_mb:.1f} MB，使用標準模式")
        if not parser.load():
            return jsonify({"success": False, "error": "無法解析 DXF 檔案"}), 400
        layers = parser.extract_layers()
    
    elapsed = time.time() - start_time
    
    # 建立專案
    project_id = db.create_project(
        name=project_name,
        source_file=filepath,
        insunits=parser.insunits
    )
    
    print(f"[parse-local] 解析完成: 找到 {len(layers)} 個圖層 ({elapsed:.2f} 秒)")
    print(f"[parse-local] 專案 ID: {project_id}")

    # 觸發背景索引 (為了後續的平行載入做準備)
    # 這裡同步執行，但因為已經讀過一次檔案，且 indexer 是串流讀取，通常很快
    try:
        from app.input.dxf_stream_parser.indexer import DXFEntityIndexer
        indexer = DXFEntityIndexer(filepath, project_id, DB_PATH)
        print("[parse-local] 開始建立 DXF 實體索引...")
        index_start = time.time()
        indexer.index()
        print(f"[parse-local] 索引建立完成 ({time.time() - index_start:.2f} 秒)")
    except Exception as e:
        print(f"[parse-local] 建立索引失敗 (不影響後續流程): {e}")
    
    # 除錯：輸出前 3 個圖層的詳細資料
    for i, (name, data) in enumerate(list(layers.items())[:3]):
        print(f"[parse-local] 圖層 '{name}': {data}")
    
    return jsonify({
        "success": True,
        "project_id": project_id,
        "layers": layers,
        "dimscale": parser.dimscale,
        "insunits": parser.insunits,
        "file_size_mb": round(file_size_mb, 2),
        "parse_time_seconds": round(elapsed, 2),
        "message": f"已找到 {len(layers)} 個圖層，請選擇要顯示的圖層"
    })


@app.route('/api/parse', methods=['POST'])
def parse_dxf():
    """
    解析 DXF 檔案並建立專案（只提取圖層清單，不提取線段）

    改進設計：上傳時只解析圖層資訊，等使用者選擇要顯示的圖層後，
    再按需載入那些圖層的線段資料，避免大型 DXF 檔案的效能問題。
    
    對於大於 30MB 的檔案，自動使用輕量級串流解析模式，
    可將 90MB 檔案的圖層提取時間從 >60s 降至 ~5s。
    """
    import time
    
    data = request.json
    filepath = data.get('filepath')
    project_name = data.get('project_name', '未命名專案')

    if not filepath or not os.path.exists(filepath):
        print(f"[parse_dxf] 檔案不存在: {filepath}")
        return jsonify({"success": False, "error": f"檔案不存在: {filepath}"}), 400

    # 檢查檔案大小，決定使用哪種解析模式
    file_size_mb = os.path.getsize(filepath) / 1024 / 1024
    large_file_threshold_mb = config.get('performance', {}).get('large_file_threshold_mb', 30)

    start_time = time.time()
    parser = DXFParser(filepath)

    try:
        if file_size_mb > large_file_threshold_mb:
            # 大檔案使用輕量級模式（只解析 HEADER + TABLES，跳過 ENTITIES）
            print(f"[parse_dxf] 檔案 {file_size_mb:.1f} MB > {large_file_threshold_mb} MB，使用輕量級模式")
            if not parser.load_lightweight():
                # 輕量級模式失敗，回退到完整載入
                print("[parse_dxf] 輕量級模式失敗，嘗試完整載入...")
                if not parser.load():
                    return jsonify({"success": False, "error": "無法解析 DXF 檔案"}), 400
                layers = parser.extract_layers()
            else:
                # 輕量級模式成功，圖層已在 parser.layers 中
                layers = parser.layers
        else:
            # 小檔案使用完整載入（支援更多功能）
            print(f"[parse_dxf] 檔案 {file_size_mb:.1f} MB，使用標準模式")
            if not parser.load():
                return jsonify({"success": False, "error": "無法解析 DXF 檔案"}), 400
            layers = parser.extract_layers()
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": f"解析 DXF 時發生錯誤: {str(e)}"}), 400
    
    elapsed = time.time() - start_time

    # 建立專案（儲存完整檔案路徑以供後續按需載入）
    project_id = db.create_project(
        name=project_name,
        source_file=filepath,  # 儲存完整路徑，而非只有檔名
        insunits=parser.insunits
    )

    print(f"[parse_dxf] 解析完成: 找到 {len(layers)} 個圖層 ({elapsed:.2f} 秒)")
    print(f"[parse_dxf] 專案 ID: {project_id}, DXF 路徑: {filepath}")
    print(f"[parse_dxf] 線段資料將在使用者選擇圖層後按需載入")

    return jsonify({
        "success": True,
        "project_id": project_id,
        "layers": layers,  # 所有圖層資訊
        "dimscale": parser.dimscale,  # DXF DIMSCALE (尺寸縮放比例)
        "insunits": parser.insunits,  # DXF INSUNITS (插入單位)
        "parse_time_seconds": round(elapsed, 2),
        "message": f"已找到 {len(layers)} 個圖層，請選擇要顯示的圖層"
    })


# ==================== 牆類型 API ====================

@app.route('/api/projects/<int:project_id>/categories', methods=['GET'])
def get_categories(project_id):
    """取得專案的牆類型"""
    categories = db.get_categories(project_id)
    return jsonify({"success": True, "data": categories})


@app.route('/api/projects/<int:project_id>/categories', methods=['POST'])
def add_category(project_id):
    """新增牆類型"""
    data = request.json
    category_id = db.add_wall_category(
        project_id=project_id,
        code=data.get('code'),
        name=data.get('name'),
        height_type=data.get('height_type'),
        height_formula=data.get('height_formula'),
        color=data.get('color', '#888888'),
        line_weight=data.get('line_weight', 1.0)
    )
    return jsonify({"success": True, "category_id": category_id})


@app.route('/api/categories/<int:category_id>', methods=['PUT'])
def update_category(category_id):
    """更新牆類型"""
    data = request.json
    success = db.update_category(category_id, **data)
    return jsonify({"success": success})


# ==================== 結構物/棟別 API ====================

@app.route('/api/projects/<int:project_id>/buildings', methods=['GET'])
def get_buildings(project_id):
    """取得專案的所有結構物/棟別"""
    buildings = db.get_buildings(project_id)
    return jsonify({"success": True, "data": buildings})


@app.route('/api/projects/<int:project_id>/buildings', methods=['POST'])
def add_building(project_id):
    """新增結構物/棟別"""
    data = request.json
    building_id = db.add_building(
        project_id=project_id,
        code=data.get('code'),
        name=data.get('name'),
        is_basement=data.get('is_basement', False),
        display_order=data.get('display_order', 0)
    )
    return jsonify({"success": True, "building_id": building_id})


@app.route('/api/buildings/<int:building_id>', methods=['PUT'])
def update_building(building_id):
    """更新結構物/棟別"""
    data = request.json
    success = db.update_building(building_id, **data)
    return jsonify({"success": success})


# ==================== 樓層 API ====================

@app.route('/api/buildings/<int:building_id>/floors', methods=['GET'])
def get_floors(building_id):
    """取得棟別的所有樓層"""
    floors = db.get_floors(building_id)
    return jsonify({"success": True, "data": floors})


@app.route('/api/projects/<int:project_id>/floors', methods=['GET'])
def get_all_floors(project_id):
    """取得專案的所有樓層（含棟別資訊）"""
    floors = db.get_all_floors_by_project(project_id)
    return jsonify({"success": True, "data": floors})


@app.route('/api/buildings/<int:building_id>/floors', methods=['POST'])
def add_floor(building_id):
    """新增樓層"""
    data = request.json
    floor_id = db.add_floor(
        building_id=building_id,
        code=data.get('code'),
        name=data.get('name'),
        floor_level=data.get('floor_level'),
        is_combined=data.get('is_combined', False),
        display_order=data.get('display_order', 0)
    )
    return jsonify({"success": True, "floor_id": floor_id})


@app.route('/api/floors/<int:floor_id>', methods=['PUT'])
def update_floor(floor_id):
    """更新樓層"""
    data = request.json
    success = db.update_floor(floor_id, **data)
    return jsonify({"success": success})


# ==================== 圖層對應 API ====================

@app.route('/api/projects/<int:project_id>/mappings', methods=['GET'])
def get_mappings(project_id):
    """取得圖層對應"""
    mappings = db.get_layer_mappings(project_id)
    return jsonify({"success": True, "data": mappings})


@app.route('/api/projects/<int:project_id>/mappings', methods=['POST'])
def set_mapping(project_id):
    """設定圖層對應"""
    data = request.json
    db.set_layer_mapping(
        project_id=project_id,
        dxf_layer=data.get('dxf_layer'),
        category_id=data.get('category_id')
    )
    return jsonify({"success": True})


# ==================== 線段 API ====================

@app.route('/api/projects/<int:project_id>/segments', methods=['GET'])
def get_segments(project_id):
    """
    取得線段資料

    Query 參數:
        category_id: 類型 ID 篩選（可選）
        exclude_merged: 是否排除已合併線段（預設 true）
    """
    category_id = request.args.get('category_id', type=int)
    exclude_merged = request.args.get('exclude_merged', 'true').lower() != 'false'
    segments = db.get_segments(project_id, category_id, exclude_merged=exclude_merged)
    return jsonify({"success": True, "data": segments})


@app.route('/api/segments/<int:segment_id>/category', methods=['PUT'])
def update_segment_category(segment_id):
    """更新線段分類"""
    data = request.json
    success = db.update_segment_category(
        segment_id=segment_id,
        category_id=data.get('category_id')
    )
    return jsonify({"success": success})


# ==================== 牆體合併 API ====================

@app.route('/api/categories/<int:category_id>/thickness', methods=['PUT'])
def update_category_thickness(category_id):
    """設定牆類型的牆厚度"""
    data = request.json
    wall_thickness = data.get('wall_thickness')
    wall_thickness_tolerance = data.get('wall_thickness_tolerance', 1.0)

    success = db.update_category(
        category_id,
        wall_thickness=wall_thickness,
        wall_thickness_tolerance=wall_thickness_tolerance
    )
    return jsonify({"success": success})


# ==================== 平行群組偵測 API ====================

@app.route('/api/projects/<int:project_id>/detect-groups', methods=['POST'])
def detect_parallel_groups(project_id):
    """
    偵測平行線群組（含重疊物件）

    請求參數:
        wall_thickness: 預期牆厚度 (mm)
        thickness_multiplier: 厚度倍數（預設 1.5）
        tolerance: 距離容許誤差 (mm)，預設 1.0
        overlap_threshold: 重疊閾值 (mm)，預設 5.0
        category_id: 可選，只偵測特定類型
        auto_save: 是否自動儲存（預設 True）

    偵測範圍: 0 到 (wall_thickness × thickness_multiplier + tolerance)
    """
    data = request.json or {}
    wall_thickness = data.get('wall_thickness', 150)  # 預設 150mm
    thickness_multiplier = data.get('thickness_multiplier', 1.5)
    tolerance = data.get('tolerance', 1.0)
    overlap_threshold = data.get('overlap_threshold', 5.0)
    category_id = data.get('category_id')
    auto_save = data.get('auto_save', True)

    # 偵測群組
    groups = merger.detect_parallel_groups(
        project_id,
        wall_thickness,
        category_id,
        thickness_multiplier,
        tolerance,
        overlap_threshold
    )

    # 統計
    overlap_count = sum(1 for g in groups if g.is_overlap)
    total_segments = sum(len(g.segment_ids) for g in groups)

    # 自動儲存
    save_result = None
    if auto_save and groups:
        save_result = merger.apply_grouping(project_id, groups)

    response = {
        "success": True,
        "groups_found": len(groups),
        "overlap_groups": overlap_count,
        "normal_groups": len(groups) - overlap_count,
        "total_segments_in_groups": total_segments,
        "groups": parallel_groups_to_dict(groups)
    }

    if save_result:
        response["save_result"] = save_result

    return jsonify(response)


@app.route('/api/projects/<int:project_id>/overlap-groups', methods=['GET'])
def get_overlap_groups(project_id):
    """
    取得重疊群組列表

    回傳供前端彈窗使用的資料
    """
    groups = merger.get_overlap_groups_for_display(project_id)

    return jsonify({
        "success": True,
        "count": len(groups),
        "groups": groups
    })


@app.route('/api/parallel-groups/<int:group_id>', methods=['GET'])
def get_parallel_group_detail(group_id):
    """取得單一群組詳細資訊"""
    detail = db.get_parallel_group_detail(group_id)

    if not detail:
        return jsonify({"success": False, "error": "群組不存在"}), 404

    return jsonify({
        "success": True,
        "data": detail
    })


@app.route('/api/segments/<int:segment_id>/group', methods=['GET'])
def get_segment_group(segment_id):
    """取得線段所屬的群組"""
    group = merger.get_group_for_segment(segment_id)

    return jsonify({
        "success": True,
        "has_group": group is not None,
        "group": group
    })


@app.route('/api/projects/<int:project_id>/parallel-groups/statistics', methods=['GET'])
def get_parallel_group_statistics(project_id):
    """取得平行群組統計資訊"""
    stats = merger.get_statistics(project_id)

    return jsonify({
        "success": True,
        "data": stats
    })


@app.route('/api/projects/<int:project_id>/clear-groups', methods=['POST'])
def clear_parallel_groups(project_id):
    """清除專案的所有平行群組"""
    count = merger.clear_groups(project_id)

    return jsonify({
        "success": True,
        "groups_cleared": count
    })


# ==================== 共線重疊偵測 API ====================

@app.route('/api/projects/<int:project_id>/detect-collinear-overlaps', methods=['POST'])
def detect_collinear_overlaps(project_id):
    """
    偵測並合併共線重疊線段

    請求參數:
        distance_tolerance: 共線距離容許誤差 (mm)，預設 5.0
        angle_tolerance: 角度容許誤差 (度)，預設 1.0
        min_overlap: 最小重疊長度 (mm)，預設 1.0
        layer_filter: 可選，只偵測特定圖層列表
        preview_only: 是否只預覽不執行合併，預設 False
    """
    data = request.json or {}
    distance_tolerance = data.get('distance_tolerance', 5.0)
    angle_tolerance = data.get('angle_tolerance', 1.0)
    min_overlap = data.get('min_overlap', 1.0)
    layer_filter = data.get('layer_filter', None)
    preview_only = data.get('preview_only', False)

    result = merger.detect_and_merge_collinear(
        project_id,
        distance_tolerance,
        angle_tolerance,
        min_overlap,
        layer_filter,
        preview_only
    )

    return jsonify(result)


@app.route('/api/projects/<int:project_id>/collinear-statistics', methods=['GET'])
def get_collinear_statistics(project_id):
    """取得共線合併統計資訊"""
    stats = merger.get_collinear_statistics(project_id)

    return jsonify({
        "success": True,
        "data": stats
    })


@app.route('/api/projects/<int:project_id>/collinear-merge-records', methods=['GET'])
def get_collinear_merge_records(project_id):
    """取得共線合併記錄列表"""
    records = db.get_collinear_merge_records(project_id)

    return jsonify({
        "success": True,
        "count": len(records),
        "data": records
    })


@app.route('/api/projects/<int:project_id>/clear-collinear-merges', methods=['POST'])
def clear_collinear_merges(project_id):
    """清除專案的所有共線合併記錄並還原線段"""
    count = db.clear_collinear_merge_records(project_id)

    return jsonify({
        "success": True,
        "records_cleared": count
    })


@app.route('/api/projects/<int:project_id>/load-layers', methods=['POST'])
def load_layers_on_demand(project_id):
    """
    按需載入指定圖層的線段資料（支援平行處理）

    在使用者選擇要顯示的圖層後呼叫此 API，從 DXF 檔案提取該圖層的線段。
    支援動態新增/刪除圖層：
    - 新增圖層：提取新圖層的線段並加入資料庫
    - 刪除圖層：不從資料庫刪除，只是前端不顯示

    請求參數:
        layers: 要載入的圖層名稱列表 (必填)
        use_parallel: 是否使用平行處理（預設 True，當圖層 >= 3 時啟用）

    回應:
        {
            "success": true,
            "layers_loaded": ["A-WALL-EXT", "A-WALL-INT"],
            "new_segments_count": 1250,
            "total_segments_count": 1250,
            "segments": [...],
            "processing_mode": "parallel" | "sequential"
        }
    """
    import time
    start_time = time.time()
    
    data = request.json
    layers_to_load = data.get('layers', [])
    use_parallel = data.get('use_parallel', True)

    if not layers_to_load:
        return jsonify({"success": False, "error": "未指定要載入的圖層"}), 400

    # 從資料庫取得專案資訊（包含 DXF 檔案路徑）
    project = db.get_project(project_id)
    if not project:
        return jsonify({"success": False, "error": "專案不存在"}), 404

    dxf_filepath = project.get('source_file')
    if not dxf_filepath or not os.path.exists(dxf_filepath):
        return jsonify({"success": False, "error": f"DXF 檔案不存在: {dxf_filepath}"}), 400

    # 檢查哪些圖層已經載入過（避免重複提取）
    existing_layers = set()
    existing_segments = db.get_segments(project_id, exclude_merged=False)
    for seg in existing_segments:
        existing_layers.add(seg['dxf_layer'])

    # 找出需要新載入的圖層
    new_layers = [layer for layer in layers_to_load if layer not in existing_layers]

    new_segments_count = 0
    processing_mode = "cached"

    if new_layers:
        print(f"[load-layers] 需要載入新圖層: {new_layers}")
        print(f"[load-layers] 從 DXF 檔案提取: {dxf_filepath}")

        # 決定使用平行或順序處理
        # 當圖層數 >= 3 時使用平行處理
        if use_parallel and len(new_layers) >= 3:
            processing_mode = "multiprocess"
            print(f"[load-layers] 使用多進程平行處理模式 ({len(new_layers)} 個圖層)")
            
            # 使用多進程協調器
            from app.input.multiprocess_processor import MultiprocessLayerCoordinator
            coordinator = MultiprocessLayerCoordinator()
            new_segments = coordinator.process_layers_concurrently(project_id, dxf_filepath, new_layers, db_path=DB_PATH)
            
        else:
            processing_mode = "sequential"
            print(f"[load-layers] 使用順序處理模式 ({len(new_layers)} 個圖層)")
            
            # 載入 DXF（使用快取）
            parser = DXFParser(dxf_filepath)
            if not parser.load():
                return jsonify({"success": False, "error": "無法載入 DXF 檔案"}), 500
            
            # 使用原有的順序處理
            new_segments = parser.extract_wall_entities(
                wall_layer_prefix=None, 
                specific_layers=new_layers
            )
        
        # 匯入新線段到資料庫
        if new_segments:
            segment_dicts = [seg.to_dict() for seg in new_segments]
            new_segments_count = db.import_segments(project_id, segment_dicts)
            print(f"[load-layers] 已匯入 {new_segments_count} 條新線段")
    else:
        print(f"[load-layers] 所有圖層 {layers_to_load} 已載入，無需重新提取")

    # 取得所有指定圖層的線段（包含之前載入的和新載入的）
    all_segments = db.get_segments_by_layers(project_id, layers_to_load, exclude_merged=False)

    # 轉換為前端需要的格式
    segments_for_frontend = []
    for seg in all_segments:
        segments_for_frontend.append({
            'id': seg['id'],
            'layer': seg['dxf_layer'],
            'entity_type': seg['entity_type'],
            'start_point': [seg['start_x'], seg['start_y']],
            'end_point': [seg['end_x'], seg['end_y']],
            'length': seg['length'],
            'vertices': json.loads(seg['vertices_json']) if seg.get('vertices_json') else None,
            'is_virtual_merged': seg.get('is_virtual_merged', 0) == 1
        })

    elapsed = time.time() - start_time
    print(f"[load-layers] 回傳 {len(segments_for_frontend)} 條線段（{len(layers_to_load)} 個圖層）")
    print(f"[load-layers] 處理模式: {processing_mode}, 總耗時: {elapsed:.2f} 秒")

    return jsonify({
        "success": True,
        "layers_loaded": layers_to_load,
        "new_layers": new_layers,
        "new_segments_count": new_segments_count,
        "total_segments_count": len(segments_for_frontend),
        "segments": segments_for_frontend,
        "processing_mode": processing_mode,
        "processing_time_seconds": round(elapsed, 2)
    })


@app.route('/api/projects/<int:project_id>/integrate-collinear', methods=['POST'])
def integrate_collinear_for_layers(project_id):
    """
    對指定圖層執行共線重疊整合和交點分割

    此 API 在使用者選擇圖層後呼叫，執行：
    1. 共線重疊整合：合併同一直線上重疊的線段
    2. 交點分割：在線段交點處斷開

    請求參數:
        layers: 圖層名稱列表 (必填)

    回應:
        {
            "success": true,
            "merged_groups": 10,
            "virtual_merged_count": 8,
            "split_count": 15,
            "updated_segments": [...]
        }
    """
    from app.business.geometry.intersection import find_all_intersections, split_segment_at_points
    
    data = request.json
    layers = data.get('layers', [])

    if not layers:
        return jsonify({"success": False, "error": "未指定圖層"}), 400

    # 取得指定圖層的線段（排除已合併的）
    raw_db_segments = db.get_segments_by_layers(project_id, layers, exclude_merged=True)

    if not raw_db_segments:
        return jsonify({
            "success": True,
            "merged_groups": 0,
            "virtual_merged_count": 0,
            "split_count": 0,
            "updated_segments": []
        })

    print(f"[integrate-collinear] 開始處理圖層 {layers}")
    print(f"  原始線段數: {len(raw_db_segments)}")

    # ==================== 步驟 1: 共線重疊整合 ====================
    collinear_groups = find_collinear_groups_by_layer(
        raw_db_segments,
        distance_tolerance=5.0,  # mm
        angle_tolerance=1.0,     # degrees
        min_overlap=1.0          # mm
    )

    # 建立虛擬合併線段
    merged_count = 0
    merged_segment_ids = set()  # 記錄被合併的原始線段 ID
    
    for group in collinear_groups:
        if len(group.segment_ids) < 2:
            continue

        # 記錄被合併的線段 ID
        for seg_id in group.segment_ids:
            merged_segment_ids.add(seg_id)

        # 取得群組內的線段
        group_segments = [
            seg for seg in raw_db_segments
            if seg['id'] in group.segment_ids
        ]

        # 合併共線線段
        merged_result = merge_collinear_chain(group_segments)
        if not merged_result:
            continue

        # 建立虛擬合併線段資料
        merged_segment_data = {
            'layer': group.layer,
            'entity_type': 'MERGED_COLLINEAR',
            'start_point': merged_result.merged_start,
            'end_point': merged_result.merged_end,
            'length': merged_result.merged_length,
            'vertices': None
        }

        # 插入虛擬合併線段
        virtual_id = db.insert_virtual_merged_segment(
            project_id,
            merged_segment_data,
            list(group.segment_ids)
        )

        # 標記原始線段為已合併
        db.mark_segments_as_merged_into(
            list(group.segment_ids),
            virtual_id
        )
        merged_count += 1

    print(f"  共線整合完成: {len(collinear_groups)} 群組, {merged_count} 虛擬合併線段")

    # ==================== 步驟 2: 交點分割 ====================
    # 取得整合後的線段（包含虛擬合併線段，排除已合併的原始線段）
    segments_after_merge = db.get_segments_by_layers(project_id, layers, exclude_merged=True)
    
    print(f"  準備進行交點分割，線段數: {len(segments_after_merge)}")
    
    # 找出所有交點
    intersections = find_all_intersections(segments_after_merge)
    
    split_count = 0
    if intersections:
        print(f"  發現 {len(intersections)} 條線段有交點需要分割")
        
        for seg_id, points in intersections.items():
            # 找到原始線段
            segment = next((s for s in segments_after_merge if s['id'] == seg_id), None)
            if not segment or not points:
                continue
            
            # 分割線段
            split_segments = split_segment_at_points(segment, points)
            
            if len(split_segments) > 1:
                # 插入分割後的線段
                new_ids = db.insert_split_segments(project_id, split_segments, seg_id)
                split_count += len(new_ids)
                
                # 標記原始線段為已分割
                db.mark_segments_as_split([seg_id])
                
                print(f"    線段 {seg_id} 分割為 {len(new_ids)} 條")
    
    print(f"  交點分割完成: {split_count} 條新線段")

    # ==================== 取得最終線段 ====================
    # 取得更新後的線段（指定圖層，排除已合併和已分割的原始線段）
    updated_segments = db.get_segments_by_layers(project_id, layers, exclude_merged=True)

    # 轉換為前端需要的格式
    segments_for_frontend = []
    for seg in updated_segments:
        segments_for_frontend.append({
            'id': seg['id'],
            'layer': seg['dxf_layer'],
            'entity_type': seg['entity_type'],
            'start_point': [seg['start_x'], seg['start_y']],
            'end_point': [seg['end_x'], seg['end_y']],
            'length': seg['length'],
            'vertices': json.loads(seg['vertices_json']) if seg.get('vertices_json') else None,
            'is_virtual_merged': seg.get('is_virtual_merged', 0) == 1
        })

    print(f"[integrate-collinear] 圖層 {layers} 處理完成，最終線段數: {len(segments_for_frontend)}")

    return jsonify({
        "success": True,
        "merged_groups": len(collinear_groups),
        "virtual_merged_count": merged_count,
        "split_count": split_count,
        "updated_segments": segments_for_frontend
    })


@app.route('/api/projects/<int:project_id>/calculate-net-length', methods=['POST'])
def calculate_net_length(project_id):
    """
    計算選定線段的淨長度（扣除共線重疊）

    當使用者選取多條線段時，此 API 會偵測共線重疊，
    並回傳扣除重疊後的實際淨長度。

    請求參數:
        segment_ids: 線段 ID 列表 (必填)
        distance_tolerance: 共線距離容許誤差 (mm)，預設 5.0
        angle_tolerance: 角度容許誤差 (度)，預設 1.0
        min_overlap: 最小重疊長度 (mm)，預設 1.0

    回應:
        {
            "success": true,
            "segment_count": 3,
            "total_length": 11520.0,    // 簡單加總 (mm)
            "net_length": 5200.0,       // 扣除重疊後的淨長度 (mm)
            "duplicate_length": 6320.0, // 重複長度 (mm)
            "overlap_groups": 1,        // 共線重疊群組數
            "by_layer": { ... },        // 按圖層分解
            "groups": [ ... ]           // 詳細群組資訊
        }
    """
    data = request.json or {}
    segment_ids = data.get('segment_ids', [])

    if not segment_ids:
        return jsonify({
            "success": False,
            "error": "segment_ids is required"
        }), 400

    # 確保所有 ID 都是整數
    try:
        segment_ids = [int(sid) for sid in segment_ids]
    except (ValueError, TypeError):
        return jsonify({
            "success": False,
            "error": "Invalid segment_ids format"
        }), 400

    distance_tolerance = data.get('distance_tolerance', 5.0)
    angle_tolerance = data.get('angle_tolerance', 1.0)
    min_overlap = data.get('min_overlap', 1.0)

    result = merger.calculate_net_length(
        segment_ids,
        distance_tolerance,
        angle_tolerance,
        min_overlap
    )

    return jsonify(result)


# ==================== 交點分割 API ====================

@app.route('/api/projects/<int:project_id>/split-at-intersections', methods=['POST'])
def split_at_intersections(project_id):
    """
    在選定線段的交點處分割線段

    此 API 會偵測選定線段之間的交點，在交點處分割線段，
    並將分割結果永久儲存到資料庫。

    請求參數:
        segment_ids: [int] - 要分割的線段 ID 列表

    回應:
        {
            "success": true,
            "original_count": 10,       // 需要分割的原始線段數
            "split_count": 25,          // 分割後的線段總數
            "new_segment_ids": [...]    // 新線段的 ID 列表
        }
    """
    from app.business.geometry.intersection import split_segments_at_intersections
    
    data = request.json or {}
    segment_ids = data.get('segment_ids', [])

    if not segment_ids:
        return jsonify({
            "success": False,
            "error": "請提供要分割的線段 ID 列表"
        }), 400

    # 確保所有 ID 都是整數
    try:
        segment_ids = [int(sid) for sid in segment_ids]
    except (ValueError, TypeError):
        return jsonify({
            "success": False,
            "error": "Invalid segment_ids format"
        }), 400

    # 從資料庫取得線段
    segments = db.get_segments_by_ids(project_id, segment_ids)
    
    if not segments:
        return jsonify({
            "success": False,
            "error": "找不到指定的線段"
        }), 404

    # 計算交點並分割
    segments_to_split, split_results = split_segments_at_intersections(segments)

    if not segments_to_split:
        return jsonify({
            "success": True,
            "message": "沒有找到需要分割的交點",
            "original_count": 0,
            "split_count": 0,
            "new_segment_ids": []
        })

    # 儲存分割結果到資料庫
    all_new_ids = []
    
    for orig_id in segments_to_split:
        if orig_id in split_results:
            new_segments = split_results[orig_id]
            new_ids = db.insert_split_segments(project_id, new_segments, orig_id)
            all_new_ids.extend(new_ids)

    # 標記原始線段為已分割
    db.mark_segments_as_split(segments_to_split)

    # 取得新線段的完整資料回傳給前端
    new_segments_data = []
    if all_new_ids:
        new_segments_data = db.get_segments_by_ids(project_id, all_new_ids)

    print(f"[split-at-intersections] 分割完成: {len(segments_to_split)} 條原始線段 -> {len(all_new_ids)} 條新線段")

    return jsonify({
        "success": True,
        "original_count": len(segments_to_split),
        "split_count": len(all_new_ids),
        "new_segment_ids": all_new_ids,
        "new_segments": new_segments_data
    })


# ==================== 中心線計算 API ====================

@app.route('/api/projects/<int:project_id>/calculate-centerlines', methods=['POST'])
def calculate_centerlines(project_id):
    """
    計算平行牆對之間的中心線

    請求參數:
        custom_thickness: 自訂牆厚度 (mm)，可選（標準厚度會自動檢查）
        custom_tolerance: 自訂厚度的容許誤差 (mm)，預設 1.0
        layer_filter: 圖層過濾列表，可選
        auto_break: 是否在交叉點自動切斷中心線，預設 True
        merge_overlaps: 是否合併重疊的中心線，預設 True
        preview_only: 是否只預覽不儲存，預設 False

    回應:
        {
            "success": true,
            "summary": {
                "total_segments": 1000,
                "parallel_pairs": 250,
                "centerlines": 200,
                "nodes": 50,
                "total_length": 25000.0,
                "total_length_m": 25.0
            },
            "centerlines": [...],
            "nodes": [...],
            "by_thickness": [
                {"thickness_mm": 150, "thickness_cm": 15, "count": 100, "total_length": 15000}
            ]
        }
    """
    data = request.json or {}
    custom_thickness = data.get('custom_thickness')
    custom_tolerance = data.get('custom_tolerance', 1.0)
    layer_filter = data.get('layer_filter')
    auto_break = data.get('auto_break', True)
    merge_overlaps = data.get('merge_overlaps', True)
    preview_only = data.get('preview_only', False)

    # 取得專案的 insunits 用於座標精度計算
    project = db.get_project(project_id)
    insunits = project.get('insunits', 0) if project else 0

    result = centerline_calculator.calculate_centerlines(
        project_id,
        custom_thickness=custom_thickness,
        custom_tolerance=custom_tolerance,
        layer_filter=layer_filter,
        auto_break=auto_break,
        merge_overlaps=merge_overlaps,
        preview_only=preview_only,
        insunits=insunits
    )

    return jsonify(result)


@app.route('/api/projects/<int:project_id>/centerlines', methods=['GET'])
def get_centerlines(project_id):
    """
    取得專案的中心線資料

    查詢參數:
        layer: 圖層篩選（可選）

    回應:
        {
            "success": true,
            "centerlines": [...],
            "nodes": [...],
            "summary": {
                "centerlines": 200,
                "nodes": 50,
                "total_length": 25000.0,
                "total_length_m": 25.0
            }
        }
    """
    layer = request.args.get('layer')
    result = centerline_calculator.get_centerlines(project_id, layer)
    return jsonify(result)


@app.route('/api/projects/<int:project_id>/centerline-nodes', methods=['GET'])
def get_centerline_nodes(project_id):
    """取得專案的中心線節點資料"""
    nodes = db.get_centerline_nodes(project_id)
    return jsonify({
        "success": True,
        "count": len(nodes),
        "nodes": nodes
    })


@app.route('/api/projects/<int:project_id>/centerline-summary', methods=['GET'])
def get_centerline_summary(project_id):
    """取得中心線統計摘要"""
    summary = centerline_calculator.get_summary(project_id)
    return jsonify({
        "success": True,
        "data": summary
    })


@app.route('/api/projects/<int:project_id>/clear-centerlines', methods=['POST'])
def clear_centerlines(project_id):
    """清除專案的所有中心線資料"""
    result = centerline_calculator.clear(project_id)
    return jsonify(result)


@app.route('/api/projects/<int:project_id>/identification-points', methods=['GET', 'POST'])
def get_identification_points(project_id):
    """
    取得指定線段的識別點（端點）

    用於前端視覺化識別點配對關係
    會自動偵測重疊的識別點並標記 overlap_group

    Query 參數 (GET):
        segment_ids[]: 線段 ID 列表

    Body 參數 (POST):
        segment_ids: [int] 線段 ID 列表

    回應:
        {
            "success": true,
            "points": [...]
        }
    """
    if request.method == 'POST':
        print(f"[DEBUG] POST /api/projects/{project_id}/identification-points")
        data = request.json or {}
        segment_ids = data.get('segment_ids', [])
    else:
        print(f"[DEBUG] GET /api/projects/{project_id}/identification-points")
        # 取得查詢參數中的線段 ID
        segment_ids = request.args.getlist('segment_ids[]', type=int)
    print(f"[DEBUG] 請求線段 IDs: {segment_ids}")

    if not segment_ids:
        return jsonify({'success': True, 'points': []})

    # 從資料庫取得線段資料
    segments = db.get_segments_by_ids(project_id, segment_ids)

    if not segments:
        return jsonify({'success': True, 'points': []})

    # 為每個線段生成識別點
    points = []
    for seg in segments:
        seg_id = seg['id']
        layer = seg.get('dxf_layer', '')

        # 起點識別點
        points.append({
            'id': f"{seg_id}_start",
            'segment_id': seg_id,
            'x': seg['start_x'],
            'y': seg['start_y'],
            'is_start': True,
            'layer': layer
        })

        # 終點識別點
        points.append({
            'id': f"{seg_id}_end",
            'segment_id': seg_id,
            'x': seg['end_x'],
            'y': seg['end_y'],
            'is_start': False,
            'layer': layer
        })

    # 偵測重疊的識別點（座標相同或非常接近）
    OVERLAP_TOLERANCE = 1.0  # mm
    overlap_groups = []
    assigned = set()

    for i, p1 in enumerate(points):
        if p1['id'] in assigned:
            continue

        # 找出與 p1 重疊的所有點
        group = [p1['id']]
        for j, p2 in enumerate(points):
            if i == j or p2['id'] in assigned:
                continue

            # 計算距離
            dx = p1['x'] - p2['x']
            dy = p1['y'] - p2['y']
            dist = (dx * dx + dy * dy) ** 0.5

            if dist < OVERLAP_TOLERANCE:
                group.append(p2['id'])
                assigned.add(p2['id'])

        if len(group) > 1:
            # 這是一個重疊群組
            overlap_groups.append(group)
            assigned.add(p1['id'])

    # 為每個點標記重疊資訊
    point_to_group = {}
    for group_idx, group in enumerate(overlap_groups):
        for idx, point_id in enumerate(group):
            point_to_group[point_id] = {
                'group': group_idx,
                'index': idx,
                'count': len(group),
                'members': group
            }

    # 更新 points 資料
    for point in points:
        if point['id'] in point_to_group:
            info = point_to_group[point['id']]
            point['overlap_group'] = info['group']
            point['overlap_index'] = info['index']
            point['overlap_count'] = info['count']
            point['overlap_members'] = info['members']
        else:
            point['overlap_group'] = None
            point['overlap_index'] = 0
            point['overlap_count'] = 1
            point['overlap_members'] = None

    print(f"[DEBUG] 回傳 {len(points)} 個識別點, {len(overlap_groups)} 個重疊群組")
    return jsonify({'success': True, 'points': points})


@app.route('/api/centerline-thicknesses', methods=['GET'])
def get_standard_thicknesses():
    """
    取得標準牆厚度列表

    回應:
        {
            "thicknesses_mm": [100, 120, 150, 180, 200],
            "thicknesses_cm": [10, 12, 15, 18, 20],
            "tolerance_mm": 1.0,
            "tolerance_cm": 0.1
        }
    """
    result = centerline_calculator.get_standard_thicknesses()
    return jsonify(result)


@app.route('/api/projects/<int:project_id>/calculate-centerlines-from-selection', methods=['POST'])
def calculate_centerlines_from_selection(project_id):
    """
    根據前端傳來的選取線段 ID 計算中心線（用於統計功能）

    此 API 不儲存到資料庫，僅返回計算結果供前端顯示統計。
    會識別未配對的線段，讓前端分開顯示「中心線長度」和「未配對線段長度」。

    請求參數:
        segment_ids: [int] - 選取的線段 ID 列表
        auto_break: bool - 是否在交叉點切斷中心線，預設 True
        merge_overlaps: bool - 是否合併重疊的中心線，預設 True

    回應:
        {
            "success": true,
            "summary": {
                "total_segments": 100,
                "parallel_pairs": 40,
                "centerlines": 35,
                "centerline_length": 25000.0,
                "centerline_length_m": 25.0,
                "uncovered_count": 20,
                "uncovered_length": 5000.0,
                "uncovered_length_m": 5.0,
                "nodes": 10
            },
            "centerlines": [...],
            "nodes": [...],
            "by_layer": [
                {
                    "layer": "A-WALL-EXT",
                    "centerline_count": 20,
                    "centerline_length": 15000.0,
                    "uncovered_count": 5,
                    "uncovered_length": 2000.0
                }
            ],
            "uncovered_segments": [...]
        }
    """
    try:
        data = request.json or {}
        segment_ids = data.get('segment_ids', [])
        auto_break = data.get('auto_break', True)
        merge_overlaps = data.get('merge_overlaps', True)

        # 優先使用前端傳入的 insunits（用戶手動選擇的單位）
        # 如果沒有傳入，才從資料庫讀取
        frontend_insunits = data.get('insunits')

        # 取得專案的 insunits 用於座標精度計算
        project = db.get_project(project_id)
        db_insunits = project.get('insunits', 0) if project else 0

        # 優先順序: 前端傳入 > 資料庫值
        insunits = frontend_insunits if frontend_insunits is not None else db_insunits

        print(f"[calculate_centerlines_from_selection] INSUNITS: frontend={frontend_insunits}, db={db_insunits}, final={insunits}")

        print(f"[calculate_centerlines_from_selection] 收到請求: project_id={project_id}, segment_ids 數量={len(segment_ids)}")
        print(f"[calculate_centerlines_from_selection] segment_ids: {segment_ids[:10]}..." if len(segment_ids) > 10 else f"[calculate_centerlines_from_selection] segment_ids: {segment_ids}")

        if not segment_ids:
            return jsonify({
                'success': False,
                'error': '請提供要計算的線段 ID 列表'
            }), 400

        # 從資料庫取得指定的線段
        print(f"[calculate_centerlines_from_selection] 正在查詢資料庫...")
        segments = db.get_segments_by_ids(project_id, segment_ids)
        print(f"[calculate_centerlines_from_selection] 從資料庫取得 {len(segments)} 條線段")

        if segments:
            print(f"[calculate_centerlines_from_selection] 第一條線段: id={segments[0].get('id')}, layer={segments[0].get('dxf_layer')}")

        if not segments:
            return jsonify({
                'success': False,
                'error': '找不到指定的線段'
            }), 404

        # 計算中心線（包含共線整合步驟）
        print(f"[calculate_centerlines_from_selection] 開始計算中心線...")
        print(f"[calculate_centerlines_from_selection] 輸入線段數: {len(segments)}")
        
        # 定義進度更新回調
        def update_progress(step_name, step_number, total_steps):
            stats_progress[project_id] = {
                'running': True,
                'step': step_name,
                'step_number': step_number,
                'total_steps': total_steps,
                'percent': int((step_number / total_steps) * 100)
            }
        
        # 初始化進度
        update_progress('準備計算...', 0, 8)
        
        try:
            result = centerline_calculator.calculate_centerlines_from_segments(
                segments,
                auto_break=auto_break,
                merge_overlaps=merge_overlaps,
                insunits=insunits,
                progress_callback=update_progress
            )
        finally:
            # 計算完成，標記為非執行中
            stats_progress[project_id] = {
                'running': False,
                'step': '計算完成',
                'step_number': 8,
                'total_steps': 8,
                'percent': 100
            }
        
        print(f"[calculate_centerlines_from_selection] 計算完成:")
        print(f"  - 總線段: {result.get('summary', {}).get('total_segments', 0)}")
        print(f"  - 平行對: {result.get('summary', {}).get('parallel_pairs', 0)}")
        print(f"  - 中心線: {result.get('summary', {}).get('centerlines', 0)}")
        print(f"  - 節點: {result.get('summary', {}).get('nodes', 0)}")
        print(f"  - 未配對: {result.get('summary', {}).get('uncovered_count', 0)}")

        return jsonify(result)

    except Exception as e:
        import traceback
        error_msg = f'計算中心線時發生內部錯誤: {str(e)}'
        print(f"[calculate_centerlines_from_selection] 錯誤: {error_msg}")
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': error_msg
        }), 500


# ==================== 統計進度 API ====================

@app.route('/api/projects/<int:project_id>/stats-progress', methods=['GET'])
def get_stats_progress(project_id):
    """
    取得統計計算進度

    回應:
        {
            "running": true/false,
            "step": "偵測平行牆配對",
            "step_number": 2,
            "total_steps": 8,
            "percent": 25
        }
    """
    progress = stats_progress.get(project_id, {
        'running': False,
        'step': '',
        'step_number': 0,
        'total_steps': 8,
        'percent': 0
    })
    return jsonify(progress)


# ==================== 計算物件 API（新功能：與統計分離）====================

@app.route('/api/projects/<int:project_id>/calculate-objects', methods=['POST'])
def calculate_objects(project_id):
    """
    計算選取物件的中心線（儲存到資料庫，不直接統計）

    此 API 執行中心線計算，並將結果儲存到 calculated_centerline_details 表，
    讓使用者可以先預覽計算結果，確認無誤後再進行統計。

    請求參數:
        segment_ids: [int] - 選取的線段 ID 列表
        auto_break: bool - 是否在交叉點切斷中心線，預設 True
        merge_overlaps: bool - 是否合併重疊的中心線，預設 True
        insunits: int - 單位設定

    回應:
        {
            "success": true,
            "batch_id": "calc_20260123_163800_123",
            "summary": {...},
            "centerlines": [...],
            "uncovered_segments": [...],
            "message": "計算完成，結果已儲存"
        }
    """
    import uuid
    from datetime import datetime

    try:
        data = request.json or {}
        segment_ids = data.get('segment_ids', [])
        auto_break = data.get('auto_break', True)
        merge_overlaps = data.get('merge_overlaps', True)
        frontend_insunits = data.get('insunits')
        assigned_type_map_raw = data.get('assigned_type_map') or {}

        if not segment_ids:
            return jsonify({
                'success': False,
                'error': '請提供要計算的線段 ID 列表'
            }), 400

        # 取得專案的 insunits
        project = db.get_project(project_id)
        db_insunits = project.get('insunits', 0) if project else 0
        insunits = frontend_insunits if frontend_insunits is not None else db_insunits
        assigned_type_map = {}
        if isinstance(assigned_type_map_raw, dict):
            for segment_id_text, type_name in assigned_type_map_raw.items():
                try:
                    segment_id = int(segment_id_text)
                except (TypeError, ValueError):
                    continue
                normalized_name = str(type_name).strip() if type_name is not None else ''
                if normalized_name:
                    assigned_type_map[segment_id] = normalized_name

        print(f"[calculate_objects] 收到請求: project_id={project_id}, segment_ids 數量={len(segment_ids)}")

        # 產生批次 ID
        batch_id = f"calc_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"

        # 從資料庫取得指定的線段
        segments = db.get_segments_by_ids(project_id, segment_ids)

        if not segments:
            return jsonify({
                'success': False,
                'error': '找不到指定的線段'
            }), 404

        # 定義進度更新回調
        def update_progress(step_name, step_number, total_steps):
            stats_progress[project_id] = {
                'running': True,
                'step': step_name,
                'step_number': step_number,
                'total_steps': total_steps,
                'percent': int((step_number / total_steps) * 100)
            }

        # 初始化進度
        update_progress('準備計算物件...', 0, 8)

        try:
            # 執行中心線計算
            result = centerline_calculator.calculate_centerlines_from_segments(
                segments,
                auto_break=auto_break,
                merge_overlaps=merge_overlaps,
                insunits=insunits,
                progress_callback=update_progress
            )

            if not result.get('success', False):
                stats_progress[project_id] = {'running': False, 'step': '計算失敗', 'percent': 0}
                return jsonify(result), 500

            # 儲存計算結果到資料庫
            update_progress('儲存計算結果...', 7, 8)

            centerlines = result.get('centerlines', [])
            uncovered = result.get('uncovered_segments', [])
            summary = result.get('summary', {})
            by_layer = result.get('by_layer', [])
            merged_segments = result.get('merged_segments', []) or []

            def _to_int(value):
                try:
                    return int(value)
                except (TypeError, ValueError):
                    return None

            def _dedupe_int_ids(values):
                seen = set()
                output = []
                for value in values or []:
                    parsed = _to_int(value)
                    if parsed is None or parsed in seen:
                        continue
                    seen.add(parsed)
                    output.append(parsed)
                return output

            # 共線合併會產生新的 segment id，這裡先建立映射回原始 source ids。
            source_ids_by_segment_id = {}
            for seg in merged_segments:
                merged_id = _to_int(seg.get('id'))
                if merged_id is None:
                    continue
                source_ids = _dedupe_int_ids(seg.get('source_ids'))
                if not source_ids:
                    source_ids = [merged_id]
                source_ids_by_segment_id[merged_id] = source_ids

            # 補上未合併線段，保證每個 segment id 都能回推來源。
            for seg in segments:
                seg_id = _to_int(seg.get('id'))
                if seg_id is not None and seg_id not in source_ids_by_segment_id:
                    source_ids_by_segment_id[seg_id] = [seg_id]

            def _resolve_source_ids(segment_id):
                seg_id = _to_int(segment_id)
                if seg_id is None:
                    return []
                return source_ids_by_segment_id.get(seg_id, [seg_id])

            def _pick_display_source_id(segment_id):
                source_ids = _resolve_source_ids(segment_id)
                if not source_ids:
                    return _to_int(segment_id)
                # 若有指派類型，優先挑被指派的來源 ID，讓顯示/命名一致。
                for sid in source_ids:
                    if sid in assigned_type_map:
                        return sid
                return source_ids[0]

            def _resolve_assigned_type_name(source_1_id, source_2_id):
                source_1_ids = _resolve_source_ids(source_1_id)
                source_2_ids = _resolve_source_ids(source_2_id)

                names_1 = [assigned_type_map[sid] for sid in source_1_ids if sid in assigned_type_map]
                names_2 = [assigned_type_map[sid] for sid in source_2_ids if sid in assigned_type_map]

                if names_1 and names_2:
                    for name in names_1:
                        if name in names_2:
                            return name
                    return names_1[0]
                if names_1:
                    return names_1[0]
                if names_2:
                    return names_2[0]
                return None

            def _build_by_layer_summary(centerline_rows, uncovered_rows):
                grouped = {}
                for cl in centerline_rows or []:
                    layer_name = cl.get('layer') or '未知'
                    if layer_name not in grouped:
                        grouped[layer_name] = {
                            'layer': layer_name,
                            'centerline_count': 0,
                            'centerline_length': 0,
                            'uncovered_count': 0,
                            'uncovered_length': 0
                        }
                    grouped[layer_name]['centerline_count'] += 1
                    grouped[layer_name]['centerline_length'] += float(cl.get('length') or 0)
                for seg in uncovered_rows or []:
                    layer_name = seg.get('layer') or seg.get('dxf_layer') or '未知'
                    if layer_name not in grouped:
                        grouped[layer_name] = {
                            'layer': layer_name,
                            'centerline_count': 0,
                            'centerline_length': 0,
                            'uncovered_count': 0,
                            'uncovered_length': 0
                        }
                    grouped[layer_name]['uncovered_count'] += 1
                    grouped[layer_name]['uncovered_length'] += float(seg.get('length') or 0)
                return list(grouped.values())

            # 先把中心線/未配對線段來源 ID 正規化回原始 segment id（避免前端吃到 900000+ 合併 ID）。
            for cl in centerlines:
                source_1_raw = cl.get('source_segment_1_id')
                source_2_raw = cl.get('source_segment_2_id')
                source_1_ids = _resolve_source_ids(source_1_raw)
                source_2_ids = _resolve_source_ids(source_2_raw)

                display_source_1_id = _pick_display_source_id(source_1_raw)
                display_source_2_id = _pick_display_source_id(source_2_raw)

                if display_source_1_id is not None:
                    cl['source_segment_1_id'] = display_source_1_id
                if display_source_2_id is not None:
                    cl['source_segment_2_id'] = display_source_2_id
                if display_source_1_id is not None and display_source_2_id is not None:
                    cl['source_pair'] = [display_source_1_id, display_source_2_id]

                if source_1_ids:
                    cl['source_segment_1_ids'] = source_1_ids
                if source_2_ids:
                    cl['source_segment_2_ids'] = source_2_ids

                if assigned_type_map:
                    assigned_name = _resolve_assigned_type_name(source_1_raw, source_2_raw)
                    if assigned_name:
                        cl['layer'] = assigned_name

            for seg in uncovered:
                seg_id_raw = seg.get('id')
                if seg_id_raw is None:
                    seg_id_raw = seg.get('segment_id')

                source_ids = _resolve_source_ids(seg_id_raw)
                if source_ids:
                    seg['source_ids'] = source_ids
                    display_seg_id = _pick_display_source_id(seg_id_raw)
                    if display_seg_id is not None:
                        seg['id'] = display_seg_id
                        seg['segment_id'] = display_seg_id

                if assigned_type_map:
                    assigned_name = next(
                        (assigned_type_map[sid] for sid in source_ids if sid in assigned_type_map),
                        None
                    )
                    if assigned_name:
                        seg['layer'] = assigned_name

            if assigned_type_map:
                by_layer = _build_by_layer_summary(centerlines, uncovered)

            batch_record_id = db.save_calculation_batch(
                project_id=project_id,
                batch_id=batch_id,
                centerlines=centerlines,
                uncovered_segments=uncovered,
                summary=summary,
                insunits=insunits
            )

            update_progress('計算完成!', 8, 8)

            print(f"[calculate_objects] 計算完成，批次 ID: {batch_id}")
            print(f"  - 中心線: {len(centerlines)} 條")
            print(f"  - 未配對: {len(uncovered)} 條")

            return jsonify({
                'success': True,
                'batch_id': batch_id,
                'batch_record_id': batch_record_id,
                'summary': summary,
                'centerlines': centerlines,
                'uncovered_segments': uncovered,
                'nodes': result.get('nodes', []),
                'by_layer': by_layer,
                'message': f'計算完成，已儲存 {len(centerlines)} 條中心線'
            })

        finally:
            stats_progress[project_id] = {
                'running': False,
                'step': '計算完成',
                'step_number': 8,
                'total_steps': 8,
                'percent': 100
            }

    except Exception as e:
        import traceback
        error_msg = f'計算物件時發生錯誤: {str(e)}'
        print(f"[calculate_objects] 錯誤: {error_msg}", flush=True)
        try:
            traceback.print_exc()
        except (BrokenPipeError, OSError, ValueError, UnicodeError):
            pass
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.flush()
            except (BrokenPipeError, OSError, ValueError, UnicodeError):
                pass
        return jsonify({
            'success': False,
            'error': error_msg
        }), 500


@app.route('/api/projects/<int:project_id>/calculated-results', methods=['GET'])
def get_all_calculated_results(project_id):
    """
    取得專案所有已計算的結果（用於顯示）
    """
    try:
        results = db.get_all_calculated_results(project_id)
        return jsonify({
            'success': True,
            'centerlines': results['centerlines'],
            'uncovered_segments': results['uncovered_segments']
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/projects/<int:project_id>/statistics-from-calculated', methods=['POST'])
def get_statistics_from_calculated(project_id):
    """
    從資料庫中取得已計算的中心線數據，並進行合併後產生統計結果

    特點：
    1. 支援跨批次合併：如果不同批次的計算結果有重疊（共線），會自動合併
    2. 只有選取的線段相關的計算結果會被納入統計
    """
    try:
        data = request.json or {}
        segment_ids = data.get('segment_ids', [])

        if not segment_ids:
            return jsonify({
                'success': False,
                'error': '請提供要統計的線段 ID 列表'
            }), 400

        print(f"[statistics-from-calculated] 收到請求: project_id={project_id}, segment_ids 數量={len(segment_ids)}")

        # 1. 取得原始數據（未合併）
        raw_centerlines = db.get_raw_centerlines_for_statistics(project_id, segment_ids)
        raw_uncovered = db.get_raw_uncovered_for_statistics(project_id, segment_ids)

        if not raw_centerlines and not raw_uncovered:
            # 檢查是否是因為未計算
            check_result = db.get_calculated_segments_in_selection(project_id, segment_ids)
            if check_result['not_calculated']:
                return jsonify({
                    'success': False,
                    'error': '部分選取線段尚未計算',
                    'not_calculated_count': len(check_result['not_calculated']),
                    'message': '請先選取線段並按「計算物件」'
                }), 400
            else:
                 return jsonify({
                    'success': True,
                    'summary': {
                        'centerlines': 0, 'centerline_length': 0,
                        'uncovered_count': 0, 'uncovered_length': 0
                    },
                    'centerlines': [], 'uncovered_segments': [], 'by_layer': []
                })

        # 2. 執行合併邏輯 (Geometry Merge)
        merged_centerlines = []
        
        # 分組偵測共線重疊
        # 注意：資料庫取出的字典鍵需符合 geometry_utils 預期 (start_x, etc.)，已符合
        layer_groups = find_collinear_groups_by_layer(raw_centerlines)
        
        # 追蹤哪些線段已被合併
        merged_ids = set()
        for layer, groups in layer_groups.items():
            for group in groups:
                merged_ids.update(group.segment_ids)
                
                # 建立合併後的中心線物件
                merged_centerlines.append({
                    'id': f"merged_{group.group_id}",
                    'layer': group.layer,
                    'start_x': group.merged_start[0],
                    'start_y': group.merged_start[1],
                    'end_x': group.merged_end[0],
                    'end_y': group.merged_end[1],
                    'length': group.merged_length,
                    'is_merged': True,
                    'member_ids': group.segment_ids
                })
        
        # 加入未被合併的獨立線段
        for cl in raw_centerlines:
            if cl['id'] not in merged_ids:
                merged_centerlines.append(cl)

        # 3. 處理未配對線段（通常不合併，或也可選合併）
        # 這裡選擇直接保留原始未配對線段
        final_uncovered = raw_uncovered

        # 4. 計算統計摘要
        total_centerline_length = sum(cl['length'] for cl in merged_centerlines)
        total_uncovered_length = sum(seg['length'] for seg in final_uncovered)

        # 按圖層分組統計
        by_layer = {}
        for cl in merged_centerlines:
            layer = cl['layer']
            if layer not in by_layer:
                by_layer[layer] = {
                    'layer': layer,
                    'centerline_count': 0, 'centerline_length': 0,
                    'uncovered_count': 0, 'uncovered_length': 0
                }
            by_layer[layer]['centerline_count'] += 1
            by_layer[layer]['centerline_length'] += cl['length']

        for seg in final_uncovered:
            layer = seg['layer']
            if layer not in by_layer:
                by_layer[layer] = {
                    'layer': layer,
                    'centerline_count': 0, 'centerline_length': 0,
                    'uncovered_count': 0, 'uncovered_length': 0
                }
            by_layer[layer]['uncovered_count'] += 1
            by_layer[layer]['uncovered_length'] += seg['length']

        print(f"[statistics-from-calculated] 統計完成 (合併後):")
        print(f"  - 原始中心線數: {len(raw_centerlines)}")
        print(f"  - 合併後中心線數: {len(merged_centerlines)}")
        print(f"  - 總長度: {total_centerline_length}")

        return jsonify({
            'success': True,
            'summary': {
                'total_segments': len(segment_ids),
                'centerlines': len(merged_centerlines),
                'centerline_length': total_centerline_length,
                'uncovered_count': len(final_uncovered),
                'uncovered_length': total_uncovered_length
            },
            'centerlines': merged_centerlines,
            'uncovered_segments': final_uncovered,
            'by_layer': list(by_layer.values()),
            'not_calculated_ids': []
        })

    except Exception as e:
        import traceback
        error_msg = f'統計時發生錯誤: {str(e)}'
        print(f"[statistics-from-calculated] 錯誤: {error_msg}")
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': error_msg
        }), 500


@app.route('/api/projects/<int:project_id>/check-calculated', methods=['POST'])
def check_calculated_segments(project_id):
    """
    檢查選取的線段中，有多少已經計算過

    請求參數:
        segment_ids: [int] - 選取的線段 ID 列表

    回應:
        {
            "success": true,
            "calculated_count": 50,
            "not_calculated_count": 10,
            "calculated_ids": [...],
            "not_calculated_ids": [...]
        }
    """
    try:
        data = request.json or {}
        segment_ids = data.get('segment_ids', [])

        if not segment_ids:
            return jsonify({
                'success': True,
                'calculated_count': 0,
                'not_calculated_count': 0,
                'calculated_ids': [],
                'not_calculated_ids': []
            })

        result = db.get_calculated_segments_in_selection(project_id, segment_ids)

        return jsonify({
            'success': True,
            'calculated_count': len(result['calculated']),
            'not_calculated_count': len(result['not_calculated']),
            'calculated_ids': result['calculated'],
            'not_calculated_ids': result['not_calculated'],
            'batches': result['batches']
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/projects/<int:project_id>/calculation-batches', methods=['GET'])
def get_calculation_batches(project_id):
    """
    取得專案的所有計算批次記錄

    回應:
        {
            "success": true,
            "batches": [...]
        }
    """
    try:
        batches = db.get_calculation_batches(project_id)
        return jsonify({
            'success': True,
            'batches': batches
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/projects/<int:project_id>/calculation-batches/<batch_id>', methods=['DELETE'])
def delete_calculation_batch(project_id, batch_id):
    """
    刪除指定的計算批次

    回應:
        {
            "success": true,
            "message": "批次已刪除"
        }
    """
    try:
        db.clear_calculation_batch(project_id, batch_id)
        return jsonify({
            'success': True,
            'message': f'批次 {batch_id} 已刪除'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


# ==================== 統計 API ====================

@app.route('/api/projects/<int:project_id>/summary', methods=['GET'])
def get_summary(project_id):
    """取得統計摘要"""
    include_merged = request.args.get('include_merged', 'false').lower() == 'true'

    summary = db.get_summary(project_id, include_merged=include_merged)
    uncategorized = db.get_uncategorized_summary(project_id)

    # 計算總長度
    total_length = sum(row['total_length'] for row in summary)
    total_count = sum(row['segment_count'] for row in summary)

    # 取得平行群組統計
    group_stats = merger.get_statistics(project_id)

    return jsonify({
        "success": True,
        "data": {
            "by_category": summary,
            "uncategorized": uncategorized,
            "total_length": total_length,
            "total_count": total_count,
            "group_statistics": group_stats
        }
    })


@app.route('/api/floors/<int:floor_id>/summary', methods=['GET'])
def get_floor_summary(floor_id):
    """取得指定樓層的統計摘要"""
    # Get project_id from floor
    cursor = db.conn.cursor()
    cursor.execute("""
        SELECT b.project_id
        FROM floors f
        JOIN buildings b ON f.building_id = b.id
        WHERE f.id = ?
    """, (floor_id,))
    row = cursor.fetchone()
    if not row:
        return jsonify({"success": False, "error": "樓層不存在"}), 404

    project_id = row[0]
    summary = db.get_summary_by_floor(project_id, floor_id)

    return jsonify({
        "success": True,
        "data": {
            "by_category": summary
        }
    })


@app.route('/api/buildings/<int:building_id>/summary', methods=['GET'])
def get_building_summary(building_id):
    """取得指定棟別的統計摘要（所有樓層合計）"""
    # Get project_id from building
    cursor = db.conn.cursor()
    cursor.execute("SELECT project_id FROM buildings WHERE id = ?", (building_id,))
    row = cursor.fetchone()
    if not row:
        return jsonify({"success": False, "error": "棟別不存在"}), 404

    project_id = row[0]
    summary = db.get_summary_by_building(project_id, building_id)

    return jsonify({
        "success": True,
        "data": {
            "by_category": summary
        }
    })


@app.route('/api/projects/<int:project_id>/hierarchy-summary', methods=['GET'])
def get_hierarchy_summary(project_id):
    """取得完整的分棟分樓層統計"""
    summary = db.get_full_hierarchy_summary(project_id)

    return jsonify({
        "success": True,
        "data": summary
    })


@app.route('/api/projects/<int:project_id>/export/csv', methods=['GET'])
def export_csv(project_id):
    """匯出 CSV 格式的統計表"""
    summary = db.get_summary(project_id)

    # 建立 CSV 內容
    lines = ["類型代碼,類型名稱,高度類型,高度公式,線段數,總長度(mm),總長度(m)"]
    for row in summary:
        length_m = row['total_length'] / 1000
        lines.append(f"{row['category_code']},{row['category_name']},{row['height_type']},{row['height_formula']},{row['segment_count']},{row['total_length']:.2f},{length_m:.2f}")

    csv_content = "\n".join(lines)
    
    return app.response_class(
        response=csv_content,
        status=200,
        mimetype='text/csv',
        headers={"Content-Disposition": f"attachment; filename=wall_summary_{project_id}.csv"}
    )


# ==================== Excel 匯出 ====================

def _extract_thickness_cm(name):
    """從類別名稱解析牆厚 (cm)，例如 '15cm外牆' -> 15。找不到回傳 None。"""
    m = re.search(r'(\d+(?:\.\d+)?)\s*cm', name, re.IGNORECASE)
    return float(m.group(1)) if m else None


def _classify_layer(name):
    """
    依類別名稱分類，回傳 (section, row_label, sub_label)。
    section: '外牆' | '內牆' | '其他'
    row_label: 最終列名 (已含厚度前綴，如 '15cm外牆')
    sub_label: '梁下' | '版下' | ''
    """
    t = _extract_thickness_cm(name)
    tcm = f"{int(t)}cm" if t is not None and t == int(t) else (f"{t}cm" if t is not None else "")

    if '帷幕' in name:
        return ('外牆', '帷幕外牆', '')
    if '連續壁' in name:
        return ('外牆', f"{tcm}連續壁" if tcm else '連續壁', '')
    if '外牆' in name:
        return ('外牆', f"{tcm}外牆" if tcm else '外牆', '')
    if '輕隔間' in name:
        return ('內牆', '輕隔間', '')
    if '輕質灌漿' in name:
        return ('內牆', '輕質灌漿牆', '')
    if '內牆' in name:
        sub = '梁下' if '梁下' in name else ('版下' if '版下' in name else '')
        label = f"{tcm}RC內牆" if tcm else 'RC內牆'
        return ('內牆', label, sub)
    if '陽台' in name:
        return ('其他', '陽台牆', '')
    if 'RC' in name or '剪力' in name:
        return ('其他', f"{tcm}RC(剪力)牆" if tcm else 'RC(剪力)牆', '')
    return ('其他', name, '')


def _build_excel_sheet(ws, layers, category_meta):
    """
    在 openpyxl worksheet ws 上寫入牆量統計表（固定格式）。
    layers: [{"layer": str, "centerlineLengthM": float}]
    category_meta: {category_name: {"wall_thickness": float|None, "height_formula": str|None}}

    固定行配置（最小情況）:
    Row 1-4:   標題與表頭
    Row 5:     空白行
    Row 6-10:  樓板（最少 5 行）
    Row 11:    空白行
    Row 12:    外牆 區段標題
    Row 13-16: 外牆 數據（最少 4 行）
    Row 17:    空白行
    Row 18:    內牆 區段標題
    Row 19:    梁下RC內牆
    Row 20:    版下RC內牆
    Row 21:    輕隔間（固定）
    Row 22:    輕質灌漿牆（固定）
    Row 23:    陽台牆（固定，與內牆不空行隔開）
    Row 24+:   其他類型
    """
    from openpyxl.styles import PatternFill, Font, Alignment, Border, Side

    # ── Styles ──────────────────────────────────────────────────
    RED_FILL     = PatternFill("solid", fgColor="CC0000")
    GRAY_FILL    = PatternFill("solid", fgColor="D9D9D9")
    SECTION_FILL = PatternFill("solid", fgColor="F2F2F2")
    WHITE_FONT   = Font(bold=True, color="FFFFFF", size=12)
    BOLD         = Font(bold=True)
    SMALL        = Font(size=9, italic=True, color="595959")
    SECT_FONT    = Font(bold=True, italic=True)

    thin   = Side(style='thin')
    BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
    CENTER = Alignment(horizontal='center', vertical='center')
    LEFT   = Alignment(horizontal='left', vertical='center')

    NUM_COLS = 5  # A ~ E

    # ── Helper writers ──────────────────────────────────────────
    def _border_row(r):
        for c in range(1, NUM_COLS + 1):
            ws.cell(row=r, column=c).border = BORDER

    def _blank_row(r):
        _border_row(r)

    def _section_header(r, label):
        cell = ws.cell(row=r, column=1, value=label)
        cell.font = SECT_FONT
        cell.fill = SECTION_FILL
        cell.alignment = LEFT
        cell.border = BORDER
        for c in range(2, NUM_COLS + 1):
            sc = ws.cell(row=r, column=c)
            sc.fill = SECTION_FILL
            sc.border = BORDER

    def _data_row(r, label='', length='', thickness='',
                  unit_weight='---', height='---'):
        ws.cell(row=r, column=1, value=label).border = BORDER
        ws.cell(row=r, column=1).alignment = LEFT

        disp_len = round(length, 2) if isinstance(length, (int, float)) and length > 0 else ''
        ws.cell(row=r, column=2, value=disp_len).border = BORDER
        ws.cell(row=r, column=2).alignment = CENTER

        ws.cell(row=r, column=3, value=thickness or '').border = BORDER
        ws.cell(row=r, column=3).alignment = CENTER

        ws.cell(row=r, column=4, value=unit_weight).border = BORDER
        ws.cell(row=r, column=4).alignment = CENTER

        ws.cell(row=r, column=5, value=height).border = BORDER
        ws.cell(row=r, column=5).alignment = CENTER

    # ── Rows 1-4: Fixed headers ─────────────────────────────────
    ws.merge_cells('A1:E1')
    c = ws['A1']
    c.value = '請輸入下表資訊'
    c.fill = RED_FILL; c.font = WHITE_FONT; c.alignment = CENTER; c.border = BORDER

    ws.merge_cells('B2:E2')
    ws['A2'].value = ''; ws['A2'].border = BORDER
    c = ws['B2']
    c.value = '牆板資訊'
    c.fill = GRAY_FILL; c.font = BOLD; c.alignment = CENTER; c.border = BORDER

    for col, h in enumerate(['', '面積/牆長', '版厚/牆厚', '單位重', '女兒牆高'], 1):
        c = ws.cell(row=3, column=col, value=h)
        c.font = BOLD; c.alignment = CENTER; c.border = BORDER

    for col, u in enumerate(['', 'm2/m', 'cm', 'tf/m2', 'm'], 1):
        c = ws.cell(row=4, column=col, value=u)
        c.font = SMALL; c.alignment = CENTER; c.border = BORDER

    # ── Row 5: Blank ────────────────────────────────────────────
    _blank_row(5)

    # ── Rows 6-10: 樓板 (min 5 rows) ───────────────────────────
    _section_header(6, '樓板：')
    for r in range(7, 11):
        _data_row(r, '', '', '', '---', '---')

    # ── Row 11: Blank ───────────────────────────────────────────
    _blank_row(11)

    # ── Classify layers ─────────────────────────────────────────
    outer_items = []            # 外牆
    inner_beam_items = []       # 梁下 RC 內牆
    inner_slab_items = []       # 版下 RC 內牆
    light_partition_len = 0.0   # 輕隔間 total length
    light_grout_len = 0.0       # 輕質灌漿牆 total length
    balcony_items = []          # 陽台牆
    other_items = []            # 剪力牆 etc.

    for item in layers:
        name = item.get('layer', '')
        length = item.get('centerlineLengthM', 0)
        frontend_category = item.get('category', '') or ''

        section, row_label, sub_label = _classify_layer(name)

        # 優先使用前端指派類型的分類（外牆/內牆/其他）
        if frontend_category in ('外牆', '內牆', '其他'):
            section = frontend_category

        t = _extract_thickness_cm(name)
        if t is None and name in category_meta:
            wt = category_meta[name].get('wall_thickness')
            if wt:
                t = wt / 10.0  # mm -> cm

        entry = {
            'name': name,
            'row_label': row_label,
            'length': length,
            'thickness': round(t, 1) if t is not None else None,
        }

        if section == '外牆':
            outer_items.append(entry)
        elif section == '內牆':
            if '輕隔間' in name:
                light_partition_len += length
            elif '輕質灌漿' in name:
                light_grout_len += length
            elif sub_label == '梁下':
                inner_beam_items.append(entry)
            elif sub_label == '版下':
                inner_slab_items.append(entry)
            else:
                # RC 內牆 without explicit 梁下/版下 -> default to 梁下
                inner_beam_items.append(entry)
        elif section == '其他':
            if '陽台' in name:
                h = 1.2  # default height
                if name in category_meta:
                    hf = category_meta[name].get('height_formula', '')
                    try:
                        hv = float(hf)
                        h = round(hv / 1000.0, 3) if hv > 10 else round(hv, 3)
                    except (ValueError, TypeError):
                        pass
                entry['height'] = h
                if entry['thickness'] is None:
                    entry['thickness'] = 12  # default 12 cm
                balcony_items.append(entry)
            else:
                other_items.append(entry)

    # ── Row 12: 外牆 section header ─────────────────────────────
    _section_header(12, '外牆：')

    # ── Rows 13+: 外牆 data (min 4 rows) ────────────────────────
    row = 13
    for entry in outer_items:
        is_curtain = '帷幕' in entry['name']
        _data_row(
            row,
            label=entry['row_label'],
            length=entry['length'],
            thickness='' if is_curtain else (entry['thickness'] or ''),
            unit_weight=0.1 if is_curtain else '---',
            height='---',
        )
        row += 1
    # Pad to min 4 data rows (rows 13-16)
    while row < 17:
        _data_row(row)
        row += 1

    # ── Blank row after 外牆 ────────────────────────────────────
    _blank_row(row)
    row += 1

    # ── 內牆 section header ─────────────────────────────────────
    _section_header(row, '內牆：')
    row += 1

    # ── 梁下 RC 內牆 (at least 1 row) ──────────────────────────
    if inner_beam_items:
        for entry in inner_beam_items:
            _data_row(row, entry['row_label'], entry['length'],
                      entry['thickness'] or '', '---', '---')
            row += 1
    else:
        _data_row(row, '梁下RC內牆', '', '', '---', '---')
        row += 1

    # ── 版下 RC 內牆 (at least 1 row) ──────────────────────────
    if inner_slab_items:
        for entry in inner_slab_items:
            _data_row(row, entry['row_label'], entry['length'],
                      entry['thickness'] or '', '---', '---')
            row += 1
    else:
        _data_row(row, '版下RC內牆', '', '', '---', '---')
        row += 1

    # ── 輕隔間 (always present) ─────────────────────────────────
    _data_row(row, '輕隔間',
              light_partition_len if light_partition_len > 0 else '',
              '---', 0.1, '---')
    row += 1

    # ── 輕質灌漿牆 (always present) ─────────────────────────────
    _data_row(row, '輕質灌漿牆',
              light_grout_len if light_grout_len > 0 else '',
              '---', 0.12, '---')
    row += 1

    # ── 陽台牆 (always present, NO blank row before) ────────────
    if balcony_items:
        for entry in balcony_items:
            _data_row(row, '陽台牆', entry['length'],
                      entry['thickness'], '---', entry['height'])
            row += 1
    else:
        _data_row(row, '陽台牆', '', 12, '---', 1.2)
        row += 1

    # ── Other custom types (剪力牆 etc.) ────────────────────────
    for entry in other_items:
        _data_row(row, entry['row_label'], entry['length'],
                  entry['thickness'] or '', '---', '---')
        row += 1

    # ── Column widths ───────────────────────────────────────────
    ws.column_dimensions['A'].width = 22
    ws.column_dimensions['B'].width = 14
    ws.column_dimensions['C'].width = 12
    ws.column_dimensions['D'].width = 10
    ws.column_dimensions['E'].width = 12
    ws.row_dimensions[1].height = 22

    return row


@app.route('/api/export/excel', methods=['POST'])
def export_excel():
    """
    匯出 Excel 牆量統計表。
    Input JSON: { "records": [{ "name", "projectId", "projectName", "layers": [{layer, centerlineLengthM}] }] }
    Output: .xlsx (single project) or .zip (multiple projects)
    """
    try:
        import openpyxl
    except ImportError:
        return jsonify({"success": False, "error": "缺少 openpyxl 套件，請執行 pip install openpyxl"}), 500

    try:
        data = request.get_json(force=True)
    except Exception as e:
        return jsonify({"success": False, "error": f"JSON 解析失敗: {e}"}), 400

    records = data.get('records', [])
    if not records:
        return jsonify({"success": False, "error": "沒有可匯出的紀錄"}), 400

    try:
        return _do_export_excel(openpyxl, records)
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        app.logger.error("Excel export error:\n%s", tb)
        return jsonify({"success": False, "error": str(e)}), 500


def _do_export_excel(openpyxl, records):
    import base64
    try:
        from openpyxl.drawing.image import Image as XlImage
        has_image_support = True
    except ImportError:
        has_image_support = False

    # Group by projectId
    project_groups = {}  # key: (projectId, projectName)
    for rec in records:
        pid = rec.get('projectId') or 'recents'
        pname = rec.get('projectName') or 'Recents'
        key = (pid, pname)
        project_groups.setdefault(key, []).append(rec)

    # Build one workbook per project
    workbooks = {}  # filename -> bytes
    for (pid, pname), recs in project_groups.items():
        wb = openpyxl.Workbook()
        wb.remove(wb.active)  # remove default sheet

        # Gather category metadata from DB if we have a numeric project_id
        category_meta = {}
        try:
            int_pid = int(pid)
            cats = db.get_categories(int_pid)
            for cat in cats:
                category_meta[cat['category_name']] = {
                    'wall_thickness': cat.get('wall_thickness'),
                    'height_formula': cat.get('height_formula'),
                }
        except (ValueError, TypeError):
            pass

        # Sheet name dedup (Excel forbids [ ] : * ? / \ in sheet names)
        _invalid_sheet = re.compile(r'[\[\]:*?/\\]')
        used_names = set()
        for rec in recs:
            raw_name = rec.get('name') or '\u7d00\u9304'
            base = _invalid_sheet.sub('_', raw_name)[:28]
            sheet_name = base
            n = 2
            while sheet_name in used_names:
                sheet_name = f"{base}({n})"
                n += 1
            used_names.add(sheet_name)

            ws = wb.create_sheet(title=sheet_name)
            last_row = _build_excel_sheet(ws, rec.get('layers', []), category_meta)

            # Embed canvas screenshot if available
            screenshot_b64 = rec.get('screenshot')
            if screenshot_b64 and has_image_support:
                try:
                    img_data = base64.b64decode(screenshot_b64)
                    img_buf = io.BytesIO(img_data)
                    img = XlImage(img_buf)
                    img.width = 720
                    img.height = 480
                    ws.add_image(img, f'A{last_row + 2}')
                except Exception as e:
                    app.logger.warning("Failed to embed screenshot: %s", e)

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        safe_name = re.sub(r'[\\/*?:"<>|]', '_', pname)
        workbooks[f"{safe_name}.xlsx"] = buf.getvalue()

    if len(workbooks) == 1:
        fname, data_bytes = next(iter(workbooks.items()))
        return send_file(
            io.BytesIO(data_bytes),
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=fname
        )

    # Multiple projects -> zip
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        for fname, data_bytes in workbooks.items():
            zf.writestr(fname, data_bytes)
    zip_buf.seek(0)
    return send_file(
        zip_buf,
        mimetype='application/zip',
        as_attachment=True,
        download_name='wall_export.zip'
    )


@app.route('/excel-icon.png')
def serve_excel_icon():
    """提供 Excel 圖示檔案"""
    # Try the exact filename with en-dash
    for candidate in [
        'Microsoft_Office_Excel_\u2013present\u2019.svg.png',
        'Microsoft_Office_Excel_(2025\u2013present).svg.png',
    ]:
        full = os.path.join(project_root, candidate)
        if os.path.exists(full):
            return send_file(full, mimetype='image/png')
    return ('', 404)


# ==================== E2K 結構圖 API ====================

from app.data.e2k_database import e2k_db
import uuid

@app.route('/api/upload-e2k', methods=['POST'])
def upload_e2k():
    """上傳並解析 E2K 結構檔案，將資訊儲存在專門儲存E2K資訊的DATABASE"""

    if 'file' not in request.files:
        return jsonify({"success": False, "error": "沒有選擇檔案"}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({"success": False, "error": "沒有選擇檔案"}), 400

    ext = file.filename.rsplit('.', 1)[1].lower() if '.' in file.filename else ''
    if ext not in ('e2k',):
        return jsonify({"success": False, "error": "不支援的檔案格式，請上傳 .e2k 檔案"}), 400

    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)

    try:
        parser = E2KParser(filepath)
        parser.parse()

        e2k_id = str(uuid.uuid4())
        
        stories = parser.get_stories()
        grids = parser.get_grids()
        
        elements_by_story = {}
        for story in stories:
            elements_by_story[story['name']] = parser.get_elements_for_story(story['name'])

        e2k_db.save_e2k(e2k_id, file.filename, stories, grids, elements_by_story)

        return jsonify({
            "success": True,
            "data": {
                "e2k_id": e2k_id,
                "filename": file.filename,
                "stories": stories,
                "grids": grids
            }
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": f"E2K 解析失敗: {str(e)}"}), 500


@app.route('/api/e2k/<e2k_id>/stories', methods=['GET'])
def get_e2k_stories(e2k_id):
    """取得 E2K 樓層列表"""
    info = e2k_db.get_e2k_info(e2k_id)
    if not info:
        return jsonify({"success": False, "error": "E2K 此紀錄不存在"}), 404

    return jsonify({
        "success": True,
        "data": {
            "stories": info['stories']
        }
    })


@app.route('/api/e2k/<e2k_id>/elements', methods=['GET'])
def get_e2k_elements(e2k_id):
    """取得指定樓層的梁柱軸線資料"""
    story = request.args.get('story')
    if not story:
        return jsonify({"success": False, "error": "請指定樓層名稱 (story 參數)"}), 400

    elements = e2k_db.get_e2k_elements(e2k_id, story)
    if elements is None:
        return jsonify({"success": False, "error": f"找不到 {story} 的結構資料"}), 404

    return jsonify({
        "success": True,
        "data": elements
    })


@app.route('/api/e2k/<e2k_id>', methods=['DELETE'])
def delete_e2k(e2k_id):
    """移除 E2K 紀錄"""
    e2k_db.delete_e2k(e2k_id)
    return jsonify({"success": True, "data": {"message": "E2K session 已移除"}})


if __name__ == '__main__':
    print("\n" + "=" * 80)
    print("Wall Quantity Calculator API Server")
    print("=" * 80)
    print("API Endpoints:")
    print("\n  專案管理:")
    print("    GET  /api/projects                          - 列出所有專案")
    print("    POST /api/projects                          - 建立新專案")
    print("    GET  /api/projects/<id>                     - 取得專案詳情")
    print("\n  結構物/棟別:")
    print("    GET  /api/projects/<id>/buildings           - 取得專案的所有棟別")
    print("    POST /api/projects/<id>/buildings           - 新增棟別")
    print("    PUT  /api/buildings/<id>                    - 更新棟別")
    print("\n  樓層:")
    print("    GET  /api/buildings/<id>/floors             - 取得棟別的所有樓層")
    print("    GET  /api/projects/<id>/floors              - 取得專案的所有樓層")
    print("    POST /api/buildings/<id>/floors             - 新增樓層")
    print("    PUT  /api/floors/<id>                       - 更新樓層")
    print("\n  牆類型:")
    print("    GET  /api/projects/<id>/categories          - 取得牆類型")
    print("    POST /api/projects/<id>/categories          - 新增牆類型")
    print("    PUT  /api/categories/<id>                   - 更新牆類型")
    print("    PUT  /api/categories/<id>/thickness         - 設定牆厚度")
    print("\n  檔案處理:")
    print("    POST /api/upload                            - 上傳 DXF 檔案")
    print("    POST /api/parse                             - 解析 DXF 並建立專案（只提取圖層清單）")
    print("    POST /api/projects/<id>/load-layers         - 按需載入指定圖層的線段資料")
    print("\n  平行群組偵測:")
    print("    POST /api/projects/<id>/detect-groups       - 偵測平行群組（含重疊物件）")
    print("    GET  /api/projects/<id>/overlap-groups      - 取得重疊群組列表")
    print("    GET  /api/parallel-groups/<id>              - 取得群組詳細資訊")
    print("    GET  /api/segments/<id>/group               - 取得線段所屬群組")
    print("    GET  /api/projects/<id>/parallel-groups/statistics - 取得群組統計")
    print("    POST /api/projects/<id>/clear-groups        - 清除所有群組")
    print("\n  共線重疊偵測:")
    print("    POST /api/projects/<id>/detect-collinear-overlaps - 偵測並合併共線重疊")
    print("    GET  /api/projects/<id>/collinear-statistics      - 取得合併統計")
    print("    GET  /api/projects/<id>/collinear-merge-records   - 取得合併記錄")
    print("    POST /api/projects/<id>/clear-collinear-merges    - 清除合併記錄")
    print("    POST /api/projects/<id>/calculate-net-length      - 計算選定線段淨長度")
    print("\n  中心線計算:")
    print("    POST /api/projects/<id>/calculate-centerlines     - 計算中心線")
    print("    GET  /api/projects/<id>/centerlines               - 取得中心線資料")
    print("    GET  /api/projects/<id>/centerline-nodes          - 取得中心線節點")
    print("    GET  /api/projects/<id>/centerline-summary        - 取得中心線統計")
    print("    POST /api/projects/<id>/clear-centerlines         - 清除中心線資料")
    print("    GET  /api/centerline-thicknesses                  - 取得標準牆厚度列表")
    print("\n  統計查詢:")
    print("    GET  /api/projects/<id>/summary             - 取得專案統計")
    print("    GET  /api/buildings/<id>/summary            - 取得棟別統計")
    print("    GET  /api/floors/<id>/summary               - 取得樓層統計")
    print("    GET  /api/projects/<id>/hierarchy-summary   - 取得完整分棟分樓層統計")
    print("    GET  /api/projects/<id>/export/csv          - 匯出 CSV")
    print("\n  E2K 結構圖:")
    print("    POST /api/upload-e2k                        - 上傳並解析 E2K 結構檔案")
    print("    GET  /api/e2k/<id>/stories                  - 取得 E2K 樓層列表")
    print("    GET  /api/e2k/<id>/elements?story=          - 取得指定樓層梁柱軸線")
    print("    DELETE /api/e2k/<id>                        - 移除 E2K session")
    print("=" * 80 + "\n")

    app.run(
        host=config['app']['host'],
        port=config['app']['port'],
        debug=config['app']['debug']
    )
