"""
单元测试 — 班级学情分析系统 v5.0
运行方式: pytest tests/ -v
"""

import pytest
import sys
import os
import sqlite3
import tempfile
import json
import bcrypt

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TestAuth:
    """认证模块测试"""

    def test_bcrypt_hash_verify(self):
        pw = "test_password_123"
        h = bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=4))
        assert bcrypt.checkpw(pw.encode(), h)
        assert not bcrypt.checkpw("wrong".encode(), h)

    def test_random_password_generation(self):
        from modules.auth import _generate_random_password
        pw1 = _generate_random_password()
        pw2 = _generate_random_password()
        assert len(pw1) == 12
        assert pw1 != pw2


class TestConfig:
    """配置模块测试"""

    def test_get_rating(self):
        import config
        assert config.get_rating(0.90) == "A"
        assert config.get_rating(0.85) == "A"
        assert config.get_rating(0.75) == "B"
        assert config.get_rating(0.70) == "B"
        assert config.get_rating(0.65) == "C"
        assert config.get_rating(0.60) == "C"
        assert config.get_rating(0.30) == "D"

    def test_get_level_label(self):
        import config
        assert config.get_level_label(0.90) == "优秀"
        assert config.get_level_label(0.75) == "良好"
        assert config.get_level_label(0.65) == "及格"
        assert config.get_level_label(0.30) == "不及格"

    def test_config_has_subjects(self):
        import config
        assert len(config.SUBJECTS) > 0
        for s in config.SUBJECTS:
            assert s in config.FULL_SCORES, f"科目 {s} 缺少满分配置"


class TestCrypto:
    """加密模块测试"""

    def test_encrypt_decrypt_roundtrip(self):
        from utils.crypto import encrypt, decrypt
        plain = "sk-test-secret-key-12345"
        cipher = encrypt(plain)
        assert cipher != plain
        assert len(cipher) > 0
        result = decrypt(cipher)
        assert result == plain

    def test_encrypt_api_key_format(self):
        from utils.crypto import encrypt_api_key, decrypt_api_key
        plain = "sk-abcdef123456"
        stored = encrypt_api_key(plain, label="deepseek")
        assert stored.startswith("deepseek::")
        result = decrypt_api_key(stored)
        assert result == plain


class TestDatabase:
    """数据库模块测试"""

    def setup_method(self):
        self.temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_db.close()

    def teardown_method(self):
        if os.path.exists(self.temp_db.name):
            os.unlink(self.temp_db.name)

    def test_create_tables_and_indexes(self):
        conn = sqlite3.connect(self.temp_db.name)
        cursor = conn.cursor()

        cursor.execute("""CREATE TABLE exams (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exam_name TEXT NOT NULL,
            exam_date TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""")

        cursor.execute("""CREATE TABLE scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exam_id INTEGER NOT NULL,
            student_id TEXT NOT NULL,
            student_name TEXT,
            class TEXT DEFAULT '',
            subject TEXT NOT NULL,
            score REAL
        )""")

        cursor.execute("CREATE INDEX idx_scores_exam ON scores(exam_id)")
        cursor.execute("CREATE INDEX idx_scores_exam_class ON scores(exam_id, class)")
        cursor.execute("CREATE UNIQUE INDEX idx_scores_unique ON scores(exam_id, student_id, subject)")

        # 验证唯一约束
        cursor.execute("INSERT INTO exams (exam_name, exam_date, created_at) VALUES (?,?,?)",
                       ("期中考试", "2026-06-20", "2026-06-20"))
        eid = cursor.lastrowid

        cursor.execute("INSERT INTO scores (exam_id, student_id, student_name, class, subject, score) VALUES (?,?,?,?,?,?)",
                       (eid, "S001", "张三", "八年级1班", "语文", 85.0))
        conn.commit()

        with pytest.raises(sqlite3.IntegrityError):
            cursor.execute("INSERT INTO scores (exam_id, student_id, student_name, class, subject, score) VALUES (?,?,?,?,?,?)",
                           (eid, "S001", "张三", "八年级1班", "语文", 90.0))
        conn.close()


class TestAnalyzer:
    """分析器测试"""

    def test_class_overview_basic(self):
        import pandas as pd
        from modules.analyzer import class_overview

        data = {
            "student_id": ["S001", "S002", "S003", "S004"],
            "student_name": ["A", "B", "C", "D"],
            "class": ["八年级1班"] * 4,
            "语文": [85, 92, 76, 88],
            "数学": [92, 88, 65, 78],
            "英语": [78, 95, 71, 82],
        }
        df = pd.DataFrame(data)
        result = class_overview(df, ["语文", "数学", "英语"], {"语文": 120, "数学": 120, "英语": 120})

        assert result is not None
        assert "语文均分" in result
        assert "数学均分" in result
        assert "总分均分" in result

    def test_student_ranking(self):
        import pandas as pd
        from modules.analyzer import student_ranking

        data = {
            "student_id": ["S001", "S002", "S003"],
            "student_name": ["A", "B", "C"],
            "class": ["八年级1班"] * 3,
            "语文": [85, 92, 76],
            "数学": [92, 88, 65],
        }
        df = pd.DataFrame(data)
        result = student_ranking(df, ["语文", "数学"])

        assert not result.empty
        assert "排名" in result.columns or "总分" in result.columns

    def test_correlation_matrix(self):
        import pandas as pd
        from modules.analyzer import correlation_matrix

        data = {
            "student_id": ["S001", "S002", "S003", "S004", "S005"],
            "student_name": ["A", "B", "C", "D", "E"],
            "class": ["八年级1班"] * 5,
            "语文": [85, 92, 76, 88, 95],
            "数学": [92, 88, 65, 78, 90],
            "英语": [78, 95, 71, 82, 88],
        }
        df = pd.DataFrame(data)
        corr = correlation_matrix(df, ["语文", "数学", "英语"])
        assert corr is not None
        assert corr.shape == (3, 3)


class TestWarning:
    """预警模块测试"""

    def test_detect_score_decline_empty(self):
        from modules.warning import detect_score_decline
        result = detect_score_decline([], 10)
        assert result.empty

    def test_detect_score_decline_single_exam(self):
        from modules.warning import detect_score_decline
        result = detect_score_decline([1], 10)
        assert result.empty

    def test_compute_student_rating(self):
        import config
        rating = config.get_rating(0.85)
        assert rating == "A"
        rating = config.get_rating(0.55)
        assert rating == "D"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
