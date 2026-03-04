"""
E2K Database Manager
Stores parsed E2K structural model data (stories, grids, beams, columns)
in a dedicated SQLite database, separate from the main wall calculator DB.
"""
import sqlite3
import json
import os
from typing import Optional, Dict, List


class E2KDatabase:
    """SQLite database for E2K structural data persistence."""

    def __init__(self, db_path: str = None):
        if db_path is None:
            _project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
            db_path = os.path.join(_project_root, 'data', 'e2k_data.db')
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        """Initialize database connection and create tables."""
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self) -> None:
        """Create E2K storage tables if they do not exist."""
        cursor = self.conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS e2k_files (
                id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                stories_json TEXT NOT NULL,
                grids_json TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS e2k_elements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                e2k_id TEXT NOT NULL,
                story_name TEXT NOT NULL,
                elements_json TEXT NOT NULL,
                FOREIGN KEY (e2k_id) REFERENCES e2k_files(id) ON DELETE CASCADE
            )
        ''')
        self.conn.commit()

    def save_e2k(self, e2k_id: str, filename: str, stories: List[dict],
                 grids: List[dict], elements_by_story: Dict[str, dict]) -> None:
        """Save a parsed E2K file (stories, grids, elements per story)."""
        cursor = self.conn.cursor()
        cursor.execute(
            'INSERT OR REPLACE INTO e2k_files (id, filename, stories_json, grids_json) '
            'VALUES (?, ?, ?, ?)',
            (e2k_id, filename, json.dumps(stories), json.dumps(grids))
        )

        cursor.execute('DELETE FROM e2k_elements WHERE e2k_id = ?', (e2k_id,))
        for story_name, elements in elements_by_story.items():
            cursor.execute(
                'INSERT INTO e2k_elements (e2k_id, story_name, elements_json) '
                'VALUES (?, ?, ?)',
                (e2k_id, story_name, json.dumps(elements))
            )
        self.conn.commit()

    def get_e2k_info(self, e2k_id: str) -> Optional[dict]:
        """Return metadata for an E2K file (stories, grids), or None if not found."""
        cursor = self.conn.cursor()
        cursor.execute('SELECT * FROM e2k_files WHERE id = ?', (e2k_id,))
        row = cursor.fetchone()
        if not row:
            return None
        return {
            'e2k_id': row['id'],
            'filename': row['filename'],
            'stories': json.loads(row['stories_json']),
            'grids': json.loads(row['grids_json']),
        }

    def get_e2k_elements(self, e2k_id: str, story_name: str) -> Optional[dict]:
        """Return beams/columns/grids for a given story, or None if not found."""
        cursor = self.conn.cursor()
        cursor.execute(
            'SELECT elements_json FROM e2k_elements '
            'WHERE e2k_id = ? AND story_name = ?',
            (e2k_id, story_name)
        )
        row = cursor.fetchone()
        if not row:
            return None
        return json.loads(row['elements_json'])

    def delete_e2k(self, e2k_id: str) -> None:
        """Delete an E2K record and its associated elements."""
        cursor = self.conn.cursor()
        cursor.execute('DELETE FROM e2k_files WHERE id = ?', (e2k_id,))
        self.conn.commit()


# Global singleton instance
e2k_db = E2KDatabase()
