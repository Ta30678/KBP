#!/usr/bin/env python
"""
Main entry point for Wall Quantity Calculator
執行此檔案來啟動應用程式
"""
import sys
import os
import json

# Add project root to Python path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

# Load config
config_path = os.path.join(project_root, 'config', 'config.json')
with open(config_path, 'r', encoding='utf-8') as f:
    config = json.load(f)

from app.api.app import app

if __name__ == '__main__':
    app.run(
        host=config['app']['host'],
        port=config['app']['port'],
        debug=config['app']['debug']
    )
