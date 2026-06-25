"""
数据迁移工具 — 班级学情分析系统 v4.5 → v5.0
将 v4.5 的 school.db 迁移到 v5.0 格式。

使用方法：
  python utils/migrate.py --source "C:/path/to/v4.5/school.db"
  或在 Streamlit 系统设置中点击「数据迁移」按钮。

迁移内容：
  1. 复制 v4.5 school.db → v5.0 data/school.db
  2. users 表添加 password_version 列（SHA256→1，bcrypt→2）
  3. scores 表添加唯一约束和索引
  4. 打印迁移报告
"""
import os
import sys
import sqlite3
import argparse
from datetime import datetime

import config
from utils.logger import get_logger

logger = get_logger()


def migrate(source_db_path, target_db_path=None, rehash_passwords=False):
    """
    执行 v4.5 → v5.0 数据迁移

    参数：
        source_db_path:   v4.5 school.db 路径
        target_db_path:   v5.0 school.db 路径（None 则使用 config.DB_PATH）
        rehash_passwords: 是否将 SHA256 密码升级为 bcrypt（耗时）

    返回：
        (success, message, report_dict)
    """
    if not os.path.exists(source_db_path):
        return False, f"源数据库不存在：{source_db_path}", {}

    if target_db_path is None:
        target_db_path = config.DB_PATH

    # 确保目标目录存在
    os.makedirs(os.path.dirname(target_db_path), exist_ok=True)

    # 1. 复制数据库文件
    import shutil
    if os.path.exists(target_db_path):
        backup_path = target_db_path + f".backup_{datetime.now():%Y%m%d_%H%M%S}"
        shutil.copy2(target_db_path, backup_path)
        logger.info("已备份目标数据库: %s", backup_path)

    shutil.copy2(source_db_path, target_db_path)
    logger.info("已复制数据库: %s → %s", source_db_path, target_db_path)

    report = {
        "source": source_db_path,
        "target": target_db_path,
        "users_migrated": 0,
        "exams_migrated": 0,
        "scores_migrated": 0,
        "passwords_rehashed": 0,
        "errors": [],
    }

    conn = sqlite3.connect(target_db_path)
    cursor = conn.cursor()

    try:
        # 2. 迁移 users 表：添加 password_version 列
        cursor.execute("PRAGMA table_info(users)")
        columns = [row[1] for row in cursor.fetchall()]
        if "password_version" not in columns:
            cursor.execute("ALTER TABLE users ADD COLUMN password_version INTEGER DEFAULT 1")
            logger.info("已添加 password_version 列到 users 表")

        # 设置已有用户的 password_version = 1（SHA256）
        cursor.execute("UPDATE users SET password_version = 1 WHERE password_version IS NULL")
        conn.commit()
        report["users_migrated"] = cursor.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        logger.info("已设置 %d 个用户的 password_version=1", report["users_migrated"])

        # 可选：将 SHA256 密码升级为 bcrypt（懒升级——登录时自动完成）
        if rehash_passwords:
            try:
                import bcrypt
                cursor.execute("SELECT COUNT(*) FROM users WHERE password_version = 1")
                pw1_count = cursor.fetchone()[0]
                if pw1_count > 0:
                    logger.info(
                        "%d 个用户使用 SHA256 密码，将在下次登录时自动升级为 bcrypt（懒升级）",
                        pw1_count
                    )
                    report["passwords_pending_bcrypt_upgrade"] = pw1_count
                else:
                    logger.info("所有用户密码已为 bcrypt 格式")
                    report["passwords_pending_bcrypt_upgrade"] = 0
            except ImportError:
                logger.warning("bcrypt 未安装，跳过密码升级检查")
                report["passwords_pending_bcrypt_upgrade"] = -1

        # 3. 迁移 scores 表：添加索引
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_scores_exam ON scores(exam_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_scores_exam_class ON scores(exam_id, class)")
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_scores_exam_student_subject ON scores(exam_id, student_id, subject)"
        )
        # 注意：唯一索引需要在无重复数据时才能创建
        cursor.execute("SELECT COUNT(*) FROM scores").fetchone()
        try:
            cursor.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_scores_unique ON scores(exam_id, student_id, subject)"
            )
        except sqlite3.IntegrityError as e:
            msg = f"scores 表存在重复数据，无法创建唯一索引：{e}"
            report["errors"].append(msg)
            logger.warning(msg)

        conn.commit()

        # 4. 统计
        report["exams_migrated"]  = cursor.execute("SELECT COUNT(*) FROM exams").fetchone()[0]
        report["scores_migrated"] = cursor.execute("SELECT COUNT(*) FROM scores").fetchone()[0]

        conn.close()

        msg = (
            f"✅ 迁移完成！\n"
            f"   用户：{report['users_migrated']} 个\n"
            f"   考试：{report['exams_migrated']} 次\n"
            f"   成绩：{report['scores_migrated']} 条\n"
            f"   错误：{len(report['errors'])} 个"
        )
        logger.info("迁移报告: %s", msg.replace("\n", "; "))
        return True, msg, report

    except Exception as e:
        conn.close()
        logger.error("迁移失败: %s", e, exc_info=True)
        return False, f"迁移失败：{e}", report


def render_migration_page():
    """
    在 Streamlit 系统设置页面中嵌入的迁移 UI。
    从 pages/settings.py 调用。
    """
    import streamlit as st
    import config

    st.subheader("📦 数据迁移（v4.5 → v5.0）")
    st.caption("将 v4.5 便携版的 school.db 迁移到 v5.0 格式。迁移前会自动备份。")

    source_path = st.text_input(
        "v4.5 数据库路径（school.db）",
        placeholder="如：D:/旧版系统/data/school.db",
        key="migrate_source"
    )

    col_m1, col_m2 = st.columns(2)
    with col_m1:
        if st.button("🔄 开始迁移", type="primary", key="btn_migrate"):
            if not source_path or not os.path.exists(source_path):
                st.error("请先输入有效的 v4.5 数据库路径")
            else:
                with st.spinner("正在迁移..."):
                    success, msg, report = migrate(source_path, config.DB_PATH)
                if success:
                    st.success(msg)
                    if report.get("errors"):
                        st.warning("迁移完成但有以下警告：")
                        for err in report["errors"]:
                            st.caption(err)
                else:
                    st.error(msg)

    with col_m2:
        if st.button("📂 选择文件", key="btn_browse_db"):
            st.info("💡 请手动输入路径（Streamlit 不支持文件浏览器）")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="班级学情分析系统 v4.5 → v5.0 数据迁移")
    parser.add_argument("--source", required=True, help="v4.5 school.db 路径")
    parser.add_argument("--target", default=None, help="v5.0 school.db 路径（默认使用 config.DB_PATH）")
    parser.add_argument("--rehash", action="store_true", help="尝试将 SHA256 密码升级为 bcrypt")
    args = parser.parse_args()

    success, message, report = migrate(args.source, args.target, args.rehash)
    print(message)
    if not success:
        sys.exit(1)
