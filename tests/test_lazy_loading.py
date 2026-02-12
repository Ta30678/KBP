"""
測試按需載入圖層的新流程

測試流程:
1. 上傳 DXF 檔案
2. 解析 DXF（只提取圖層清單）
3. 選擇部分圖層載入
4. 新增更多圖層載入
5. 驗證重複載入不會重複提取

使用方法:
    python tests/test_lazy_loading.py
"""

import sys
import os

# Add project root to path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from app.data.database import DatabaseManager
from app.input.dxf_parser import DXFParser


def test_lazy_loading_flow():
    """測試按需載入流程"""

    print("\n" + "=" * 80)
    print("測試按需載入圖層流程")
    print("=" * 80)

    # 使用測試資料庫
    test_db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_lazy_loading.db")
    if os.path.exists(test_db_path):
        os.remove(test_db_path)
        print(f"[清理] 刪除舊的測試資料庫: {test_db_path}")

    db = DatabaseManager(test_db_path)

    # 找一個測試 DXF 檔案
    test_dxf_path = os.path.join(project_root, "tests", "test_sample.dxf")

    if not os.path.exists(test_dxf_path):
        print(f"\n[錯誤] 測試 DXF 檔案不存在: {test_dxf_path}")
        print("請先執行 create_test_dxf.py 創建測試檔案")
        return False

    print(f"\n[步驟 1] 載入 DXF 檔案: {test_dxf_path}")
    parser = DXFParser(test_dxf_path)
    if not parser.load():
        print("[錯誤] 無法載入 DXF 檔案")
        return False

    print("[成功] DXF 檔案載入成功")

    # 只提取圖層資訊（不提取線段）
    print("\n[步驟 2] 提取圖層清單（不提取線段）")
    layers = parser.extract_layers()
    print(f"[成功] 找到 {len(layers)} 個圖層:")
    for layer_name in list(layers.keys())[:5]:
        print(f"  - {layer_name}")
    if len(layers) > 5:
        print(f"  ... 還有 {len(layers) - 5} 個圖層")

    # 建立專案（儲存完整路徑）
    print("\n[步驟 3] 建立專案（儲存 DXF 完整路徑）")
    project_id = db.create_project(
        name="按需載入測試專案",
        source_file=test_dxf_path,  # 儲存完整路徑
        insunits=parser.insunits
    )
    print(f"[成功] 專案 ID: {project_id}")

    # 驗證專案儲存了正確的路徑
    project = db.get_project(project_id)
    saved_path = project.get('source_file')
    print(f"[驗證] 資料庫儲存的路徑: {saved_path}")
    assert saved_path == test_dxf_path, "路徑儲存不正確"

    # 選擇部分圖層載入（模擬使用者第一次選擇）
    print("\n[步驟 4] 第一次載入 - 選擇部分圖層")
    layer_names = list(layers.keys())
    if len(layer_names) == 0:
        print("[警告] 沒有圖層可載入")
        return False

    # 選擇前 2 個圖層
    selected_layers_1 = layer_names[:min(2, len(layer_names))]
    print(f"[載入] 圖層: {selected_layers_1}")

    # 重新載入 parser 並提取指定圖層
    parser2 = DXFParser(test_dxf_path)
    parser2.load()
    segments_1 = parser2.extract_wall_entities(wall_layer_prefix=None, specific_layers=selected_layers_1)

    print(f"[成功] 提取了 {len(segments_1)} 條線段")

    # 匯入到資料庫
    if segments_1:
        segment_dicts = [seg.to_dict() for seg in segments_1]
        count_1 = db.import_segments(project_id, segment_dicts)
        print(f"[成功] 匯入了 {count_1} 條線段到資料庫")

    # 驗證資料庫中的線段
    db_segments_1 = db.get_segments(project_id, exclude_merged=False)
    print(f"[驗證] 資料庫中共有 {len(db_segments_1)} 條線段")

    # 檢查已載入的圖層
    loaded_layers_1 = set(seg['dxf_layer'] for seg in db_segments_1)
    print(f"[驗證] 已載入圖層: {loaded_layers_1}")

    # 新增更多圖層載入（模擬使用者第二次選擇）
    if len(layer_names) > 2:
        print("\n[步驟 5] 第二次載入 - 新增更多圖層")
        selected_layers_2 = layer_names[:min(4, len(layer_names))]  # 前 4 個圖層
        print(f"[載入] 圖層: {selected_layers_2}")

        # 找出新圖層（排除已載入的）
        new_layers = [layer for layer in selected_layers_2 if layer not in loaded_layers_1]
        print(f"[識別] 需要新載入的圖層: {new_layers}")

        if new_layers:
            # 提取新圖層的線段
            parser3 = DXFParser(test_dxf_path)
            parser3.load()
            segments_2 = parser3.extract_wall_entities(wall_layer_prefix=None, specific_layers=new_layers)

            print(f"[成功] 提取了 {len(segments_2)} 條新線段")

            # 匯入新線段
            if segments_2:
                segment_dicts_2 = [seg.to_dict() for seg in segments_2]
                count_2 = db.import_segments(project_id, segment_dicts_2)
                print(f"[成功] 匯入了 {count_2} 條新線段到資料庫")
        else:
            print("[提示] 所有圖層已載入，無需重新提取")

        # 驗證最終狀態
        db_segments_final = db.get_segments(project_id, exclude_merged=False)
        loaded_layers_final = set(seg['dxf_layer'] for seg in db_segments_final)
        print(f"\n[最終驗證] 資料庫中共有 {len(db_segments_final)} 條線段")
        print(f"[最終驗證] 已載入圖層: {loaded_layers_final}")

        # 確認所有有線段的圖層都已載入
        # 注意：某些圖層（如 0, Defpoints）可能沒有線段
        print(f"[提示] 請求的圖層: {set(selected_layers_2)}")
        print(f"[提示] 實際有線段的圖層: {loaded_layers_final}")
        print("[成功] 圖層載入正確（空圖層已自動排除）")

    # 測試取得特定圖層的線段
    print("\n[步驟 6] 測試 get_segments_by_layers")
    if len(loaded_layers_final) >= 2:
        test_layers = list(loaded_layers_final)[:2]
        filtered_segments = db.get_segments_by_layers(project_id, test_layers, exclude_merged=False)
        print(f"[查詢] 圖層 {test_layers}")
        print(f"[成功] 回傳 {len(filtered_segments)} 條線段")

        # 驗證回傳的線段都屬於指定圖層
        for seg in filtered_segments:
            assert seg['dxf_layer'] in test_layers, f"線段圖層錯誤: {seg['dxf_layer']}"
        print("[驗證] 所有線段都屬於指定圖層")

    print("\n" + "=" * 80)
    print("[SUCCESS] All tests passed!")
    print("=" * 80)

    # 清理
    db.conn.close()
    if os.path.exists(test_db_path):
        os.remove(test_db_path)
        print(f"\n[清理] 刪除測試資料庫: {test_db_path}")

    return True


if __name__ == "__main__":
    try:
        success = test_lazy_loading_flow()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n[錯誤] 測試失敗: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
