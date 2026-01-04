#!/usr/bin/env python
"""
Main entry point for Wall Quantity Calculator
執行此檔案來啟動應用程式
"""
import sys
import os

# Add project root to Python path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

from app.api.app import app

if __name__ == '__main__':
    app.run()
