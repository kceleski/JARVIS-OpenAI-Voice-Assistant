"""
Database module for persistent memory storage in JARVIS Voice Assistant.
Handles conversation history, user preferences, and session tracking.
"""

import sqlite3
import json
from datetime import datetime
from typing import List, Dict, Optional, Tuple
import os


class JarvisDatabase:
    """
    SQLite database manager for JARVIS assistant persistent storage.
    """

    def __init__(self, db_path: str = "jarvis_memory.db"):
        """
        Initialize database connection and create tables if they don't exist.

        Args:
            db_path: Path to the SQLite database file
        """
        self.db_path = db_path
        self.conn = None
        self.cursor = None
        self._connect()
        self._create_tables()

    def _connect(self):
        """Establish database connection."""
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.cursor = self.conn.cursor()

    def _create_tables(self):
        """Create database tables if they don't exist."""

        # Sessions table - tracks individual conversation sessions
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS sessions (
                session_id INTEGER PRIMARY KEY AUTOINCREMENT,
                start_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                end_time TIMESTAMP,
                language TEXT DEFAULT 'en',
                interface_type TEXT DEFAULT 'cli',
                total_interactions INTEGER DEFAULT 0
            )
        ''')

        # Conversations table - stores individual messages
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                role TEXT NOT NULL,
                message TEXT NOT NULL,
                tokens_used INTEGER,
                FOREIGN KEY (session_id) REFERENCES sessions (session_id)
            )
        ''')

        # User preferences table
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS preferences (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Statistics table
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS statistics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date DATE DEFAULT CURRENT_DATE,
                total_tokens INTEGER DEFAULT 0,
                total_conversations INTEGER DEFAULT 0,
                total_sessions INTEGER DEFAULT 0
            )
        ''')

        self.conn.commit()

    # Session Management
    def create_session(self, language: str = 'en', interface_type: str = 'cli') -> int:
        """
        Create a new conversation session.

        Args:
            language: Language code (en, tr, etc.)
            interface_type: Type of interface (cli, gui)

        Returns:
            session_id: ID of the created session
        """
        self.cursor.execute('''
            INSERT INTO sessions (language, interface_type)
            VALUES (?, ?)
        ''', (language, interface_type))
        self.conn.commit()
        return self.cursor.lastrowid

    def end_session(self, session_id: int):
        """
        Mark a session as ended.

        Args:
            session_id: ID of the session to end
        """
        self.cursor.execute('''
            UPDATE sessions
            SET end_time = CURRENT_TIMESTAMP,
                total_interactions = (
                    SELECT COUNT(*) FROM conversations
                    WHERE session_id = ? AND role = 'user'
                )
            WHERE session_id = ?
        ''', (session_id, session_id))
        self.conn.commit()

    def get_current_session(self, language: str = 'en', interface_type: str = 'cli') -> int:
        """
        Get the most recent active session or create a new one.

        Args:
            language: Language code
            interface_type: Type of interface

        Returns:
            session_id: ID of the current session
        """
        # Check for active sessions (no end_time)
        self.cursor.execute('''
            SELECT session_id FROM sessions
            WHERE end_time IS NULL
            AND language = ?
            AND interface_type = ?
            ORDER BY start_time DESC
            LIMIT 1
        ''', (language, interface_type))

        result = self.cursor.fetchone()
        if result:
            return result[0]
        else:
            return self.create_session(language, interface_type)

    # Conversation Management
    def add_message(self, session_id: int, role: str, message: str, tokens_used: int = 0):
        """
        Add a message to the conversation history.

        Args:
            session_id: ID of the session
            role: Role of the speaker ('user', 'assistant', 'system')
            message: The message text
            tokens_used: Number of tokens used (optional)
        """
        self.cursor.execute('''
            INSERT INTO conversations (session_id, role, message, tokens_used)
            VALUES (?, ?, ?, ?)
        ''', (session_id, role, message, tokens_used))
        self.conn.commit()

    def get_conversation_history(self, session_id: int, limit: Optional[int] = None) -> List[Dict]:
        """
        Retrieve conversation history for a session.

        Args:
            session_id: ID of the session
            limit: Maximum number of messages to retrieve (None for all)

        Returns:
            List of message dictionaries
        """
        query = '''
            SELECT id, timestamp, role, message, tokens_used
            FROM conversations
            WHERE session_id = ?
            ORDER BY timestamp ASC
        '''

        if limit:
            query += f' LIMIT {limit}'

        self.cursor.execute(query, (session_id,))
        rows = self.cursor.fetchall()

        return [
            {
                'id': row[0],
                'timestamp': row[1],
                'role': row[2],
                'message': row[3],
                'tokens_used': row[4]
            }
            for row in rows
        ]

    def get_recent_history(self, session_id: int, max_messages: int = 10) -> List[str]:
        """
        Get recent conversation history formatted for OpenAI API context.

        Args:
            session_id: ID of the session
            max_messages: Maximum number of messages to retrieve

        Returns:
            List of formatted message strings
        """
        messages = self.get_conversation_history(session_id, limit=max_messages)

        formatted = []
        for msg in messages:
            if msg['role'] == 'user':
                formatted.append(f"User: {msg['message']}")
            elif msg['role'] == 'assistant':
                formatted.append(f"AI: {msg['message']}")

        return formatted

    def get_all_sessions(self, limit: int = 20) -> List[Dict]:
        """
        Get all conversation sessions.

        Args:
            limit: Maximum number of sessions to retrieve

        Returns:
            List of session dictionaries
        """
        self.cursor.execute('''
            SELECT session_id, start_time, end_time, language,
                   interface_type, total_interactions
            FROM sessions
            ORDER BY start_time DESC
            LIMIT ?
        ''', (limit,))

        rows = self.cursor.fetchall()

        return [
            {
                'session_id': row[0],
                'start_time': row[1],
                'end_time': row[2],
                'language': row[3],
                'interface_type': row[4],
                'total_interactions': row[5]
            }
            for row in rows
        ]

    # Preferences Management
    def set_preference(self, key: str, value: any):
        """
        Set a user preference.

        Args:
            key: Preference key
            value: Preference value (will be JSON serialized)
        """
        value_str = json.dumps(value)
        self.cursor.execute('''
            INSERT OR REPLACE INTO preferences (key, value, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
        ''', (key, value_str))
        self.conn.commit()

    def get_preference(self, key: str, default=None):
        """
        Get a user preference.

        Args:
            key: Preference key
            default: Default value if preference doesn't exist

        Returns:
            Preference value or default
        """
        self.cursor.execute('''
            SELECT value FROM preferences WHERE key = ?
        ''', (key,))

        result = self.cursor.fetchone()
        if result:
            return json.loads(result[0])
        return default

    def get_all_preferences(self) -> Dict:
        """
        Get all user preferences.

        Returns:
            Dictionary of all preferences
        """
        self.cursor.execute('SELECT key, value FROM preferences')
        rows = self.cursor.fetchall()

        return {row[0]: json.loads(row[1]) for row in rows}

    # Statistics and Analytics
    def get_total_conversations(self) -> int:
        """Get total number of conversations across all sessions."""
        self.cursor.execute('SELECT COUNT(*) FROM conversations WHERE role = "user"')
        return self.cursor.fetchone()[0]

    def get_total_tokens_used(self) -> int:
        """Get total number of tokens used across all conversations."""
        self.cursor.execute('SELECT SUM(tokens_used) FROM conversations')
        result = self.cursor.fetchone()[0]
        return result if result else 0

    def get_session_stats(self, session_id: int) -> Dict:
        """
        Get statistics for a specific session.

        Args:
            session_id: ID of the session

        Returns:
            Dictionary of session statistics
        """
        self.cursor.execute('''
            SELECT
                COUNT(*) as total_messages,
                SUM(CASE WHEN role = 'user' THEN 1 ELSE 0 END) as user_messages,
                SUM(CASE WHEN role = 'assistant' THEN 1 ELSE 0 END) as ai_messages,
                SUM(tokens_used) as total_tokens
            FROM conversations
            WHERE session_id = ?
        ''', (session_id,))

        row = self.cursor.fetchone()

        return {
            'total_messages': row[0],
            'user_messages': row[1],
            'ai_messages': row[2],
            'total_tokens': row[3] if row[3] else 0
        }

    # Search functionality
    def search_conversations(self, query: str, limit: int = 50) -> List[Dict]:
        """
        Search conversations by keyword.

        Args:
            query: Search query
            limit: Maximum number of results

        Returns:
            List of matching conversation dictionaries
        """
        self.cursor.execute('''
            SELECT c.id, c.session_id, c.timestamp, c.role, c.message,
                   s.start_time, s.language
            FROM conversations c
            JOIN sessions s ON c.session_id = s.session_id
            WHERE c.message LIKE ?
            ORDER BY c.timestamp DESC
            LIMIT ?
        ''', (f'%{query}%', limit))

        rows = self.cursor.fetchall()

        return [
            {
                'id': row[0],
                'session_id': row[1],
                'timestamp': row[2],
                'role': row[3],
                'message': row[4],
                'session_start': row[5],
                'language': row[6]
            }
            for row in rows
        ]

    # Cleanup and maintenance
    def clear_old_sessions(self, days: int = 30):
        """
        Delete sessions older than specified days.

        Args:
            days: Number of days to keep
        """
        self.cursor.execute('''
            DELETE FROM conversations
            WHERE session_id IN (
                SELECT session_id FROM sessions
                WHERE start_time < datetime('now', '-' || ? || ' days')
            )
        ''', (days,))

        self.cursor.execute('''
            DELETE FROM sessions
            WHERE start_time < datetime('now', '-' || ? || ' days')
        ''', (days,))

        self.conn.commit()

    def close(self):
        """Close database connection."""
        if self.conn:
            self.conn.close()

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()


# Convenience function for quick access
def get_database(db_path: str = "jarvis_memory.db") -> JarvisDatabase:
    """
    Get a database instance.

    Args:
        db_path: Path to the database file

    Returns:
        JarvisDatabase instance
    """
    return JarvisDatabase(db_path)


if __name__ == "__main__":
    # Simple test of database functionality
    print("Testing JARVIS Database...")

    db = JarvisDatabase("test_jarvis.db")

    # Create a session
    session_id = db.create_session(language='en', interface_type='test')
    print(f"Created session: {session_id}")

    # Add some messages
    db.add_message(session_id, 'user', 'Hello JARVIS!')
    db.add_message(session_id, 'assistant', 'Hello! How can I help you today?')
    db.add_message(session_id, 'user', 'What is the weather?')
    db.add_message(session_id, 'assistant', 'I apologize, but I don\'t have access to real-time weather data.')

    # Retrieve history
    history = db.get_conversation_history(session_id)
    print(f"\nConversation history ({len(history)} messages):")
    for msg in history:
        print(f"  [{msg['role']}] {msg['message']}")

    # Set preferences
    db.set_preference('voice_speed', 1.0)
    db.set_preference('language', 'en')
    print(f"\nPreferences: {db.get_all_preferences()}")

    # Get stats
    stats = db.get_session_stats(session_id)
    print(f"\nSession stats: {stats}")

    # End session
    db.end_session(session_id)
    print(f"\nSession {session_id} ended")

    # Cleanup
    db.close()
    os.remove("test_jarvis.db")
    print("\nDatabase test completed successfully!")
