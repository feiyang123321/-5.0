"""
数据导入模块 - 班级学情智能分析与预警系统 v5.0（数据库性能优化版）
支持多班级的数据存储和查询

核心优化：
  1. 数据库索引加速查询
  2. 批量 executemany 写入替代逐行插入
  3. 消除模块级自动初始化副作用
  4. 统一日志记录，消除裸 except: pass
  5. 班级上限从配置读取，不再硬编码
"""

import pandas as pd
import sqlite3
import os
import re
from datetime import datetime

import config
from utils.logger import get_logger

logger = get_logger()


def init_database():
    """
    初始化数据库：创建表（如果不存在）、创建索引并迁移旧数据
    新增 class 字段支持多班级
    """
    conn = sqlite3.connect(config.DB_PATH)
    cursor = conn.cursor()

    # 创建 exams 表（v6.0: 新增 grade_name）
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS exams (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exam_name TEXT NOT NULL,
            exam_date TEXT NOT NULL,
            grade_name TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
    ''')

    # v6.0 迁移: 添加 grade_name 列
    try:
        cursor.execute("ALTER TABLE exams ADD COLUMN grade_name TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass

    # 创建 scores 表（含 class 字段）
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exam_id INTEGER NOT NULL,
            student_id TEXT NOT NULL,
            student_name TEXT,
            class TEXT DEFAULT '',
            subject TEXT NOT NULL,
            score REAL,
            FOREIGN KEY (exam_id) REFERENCES exams(id)
        )
    ''')

    # 检查旧表是否缺少 class 列，添加迁移
    cursor.execute("PRAGMA table_info(scores)")
    columns = [col[1] for col in cursor.fetchall()]
    if 'class' not in columns:
        cursor.execute("ALTER TABLE scores ADD COLUMN class TEXT DEFAULT ''")
        logger.info("数据库迁移：为 scores 表添加 class 列")

    # 创建索引（性能优化）
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_scores_exam ON scores(exam_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_scores_exam_class ON scores(exam_id, class)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_scores_exam_student_subject ON scores(exam_id, student_id, subject)")
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_scores_unique ON scores(exam_id, student_id, subject)")

    conn.commit()
    conn.close()
    logger.info("数据库初始化完成，索引已创建")


def validate_excel_structure(df):
    """
    校验上传的 Excel 文件结构是否符合要求
    支持可选班级列：如果包含"班级"列，则按班级拆分数据
    """
    errors = []
    warnings = []

    # 必填列（学号和至少一个成绩列）
    required_keywords = ["学号", "姓名"]
    optional_subjects = config.SUBJECTS

    # 检查必填列
    found_required = [col for col in df.columns if any(kw in str(col) for kw in required_keywords)]
    if len(found_required) < 2:
        errors.append(f"缺少必填列，需要包含'学号'和'姓名'列，当前列名：{list(df.columns)}")

    # 检查是否有成绩列
    found_subjects = [col for col in df.columns if any(sub in str(col) for sub in optional_subjects)]
    if not found_subjects:
        errors.append(f"未检测到成绩列，请在Excel中加入以下科目列：{optional_subjects}")

    # 检测班级列（可选）
    has_class_col = any("班级" in str(col) for col in df.columns)
    if has_class_col:
        warnings.append("检测到「班级」列，将按班级自动归类")

    # v6.0: 检测年级列（可选，优先从文件名或列名获取）
    has_grade_col = any("年级" in str(col) for col in df.columns)

    # 检查空行
    empty_rows = df.isnull().all(axis=1).sum()
    if empty_rows > 0:
        warnings.append(f"检测到{empty_rows}行全空数据，将自动跳过")

    return errors, warnings, found_subjects, has_class_col, has_grade_col


def validate_score_range(df, subject_cols):
    """校验成绩数值范围是否合理"""
    anomalies = []

    for col in subject_cols:
        if col in df.columns:
            full_score = 100
            for subj in config.FULL_SCORES:
                if subj in str(col):
                    full_score = config.FULL_SCORES[subj]
                    break

            for idx, val in df[col].items():
                if pd.isna(val):
                    continue
                try:
                    val_float = float(val)
                    if val_float > full_score * 10:
                        anomalies.append({
                            'row': idx + 2,
                            'column': col,
                            'value': val,
                            'reason': f'成绩{val}远超满分{full_score}，可能录入错误'
                        })
                    elif val_float < 0:
                        anomalies.append({
                            'row': idx + 2,
                            'column': col,
                            'value': val,
                            'reason': '成绩不能为负数'
                        })
                except (ValueError, TypeError):
                    anomalies.append({
                        'row': idx + 2,
                        'column': col,
                        'value': val,
                        'reason': '成绩不是有效数字'
                    })

    return anomalies


def load_exam_data(uploaded_file, exam_name, exam_date, grade=None):
    """
    主函数：加载 Excel 成绩数据并存入 SQLite
    支持 Excel 中包含「年级」和「班级」列（可选），自动归类

    参数：
    - uploaded_file: Streamlit 上传的文件对象
    - exam_name: 考试名称
    - exam_date: 考试日期（YYYY-MM-DD 格式）
    - grade: 年级名称（可选，优先从 Excel 列读取）

    返回：
    - (success, message, preview_df, class_stats)
    """
    try:
        # 读取 Excel
        if uploaded_file.name.endswith('.xlsx'):
            df = pd.read_excel(uploaded_file, engine='openpyxl')
        else:
            df = pd.read_excel(uploaded_file, engine='xlrd')

        # 去掉全空行
        df = df.dropna(how='all').reset_index(drop=True)

        # 校验文件结构
        errors, warnings, subject_cols, has_class_col, has_grade_col = validate_excel_structure(df)
        if errors:
            return False, " | ".join(errors), None, {}

        # 数据清洗
        df.columns = df.columns.str.strip()

        # 成绩范围校验
        anomalies = validate_score_range(df, subject_cols)

        # 判断班级列
        class_col = None
        if has_class_col:
            for col in df.columns:
                if "班级" in str(col):
                    class_col = col
                    break

        # v6.0: 判断年级列
        grade_col = None
        excel_grade = None
        if has_grade_col:
            for col in df.columns:
                if "年级" in str(col):
                    grade_col = col
                    break
            if grade_col:
                vals = df[grade_col].dropna().unique()
                excel_grade = str(vals[0]) if len(vals) > 0 else None

        # 最终年级：Excel 列 > 参数传入 > 默认
        final_grade = excel_grade or grade or config.GRADE_NAME

        conn = sqlite3.connect(config.DB_PATH)
        cursor = conn.cursor()

        # 插入考试记录（v6.0: 含 grade_name）
        cursor.execute(
            "INSERT INTO exams (exam_name, exam_date, grade_name, created_at) VALUES (?, ?, ?, ?)",
            (exam_name, exam_date, final_grade, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )
        exam_id = cursor.lastrowid
        logger.info("新建考试记录: exam_id=%s, exam_name=%s", exam_id, exam_name)

        # 收集成绩记录（长格式存储，含 class 字段）
        rows_to_insert = []
        class_stats = {}  # 统计各班人数
        fallback_seq = 0

        for _, row in df.iterrows():
            student_id = str(row.get('学号', row.get('学生编号', ''))).strip()
            if not student_id:
                fallback_seq += 1
                student_id = f'STU{fallback_seq}'
            student_name = str(row.get('姓名', '')).strip()

            # 获取当前年级对应的班级前缀（v6.0 修复：根据实际年级动态获取）
            grade_prefix = config.get_grade_info(final_grade).get("class_prefix", final_grade)

            # 提取班级信息
            stu_class = ""
            if class_col and class_col in df.columns:
                raw_class = row.get(class_col)
                if pd.notna(raw_class):
                    stu_class = str(raw_class).strip()
                    # 自动补全班级前缀（使用当前年级对应的前缀，而非全局CLASS_PREFIX）
                    if stu_class and not stu_class.startswith(grade_prefix):
                        if stu_class.isdigit():
                            stu_class = f"{grade_prefix}{stu_class}班"
                        elif "班" in stu_class:
                            stu_class = f"{grade_prefix}{stu_class}"

            if stu_class:
                class_stats[stu_class] = class_stats.get(stu_class, 0) + 1

            for col in subject_cols:
                if col in df.columns:
                    score = row[col]
                    if pd.notna(score):
                        try:
                            score_val = float(score)
                            rows_to_insert.append(
                                (exam_id, student_id, student_name, stu_class, col, score_val)
                            )
                        except (ValueError, TypeError):
                            logger.warning(
                                "成绩格式错误，跳过: student_id=%s, subject=%s, value=%s",
                                student_id, col, score
                            )
                            continue

        # 批量插入成绩记录
        if rows_to_insert:
            cursor.executemany(
                "INSERT INTO scores (exam_id, student_id, student_name, class, subject, score) VALUES (?, ?, ?, ?, ?, ?)",
                rows_to_insert
            )
            rows_inserted = cursor.rowcount
            logger.info("批量插入 %d 条成绩记录", rows_inserted)
        else:
            rows_inserted = 0
            logger.warning("未找到任何有效成绩记录")

        # 班级数据校验：检测异常班级号（超出 1~CLASS_COUNT 范围）
        invalid_classes = []
        for cls_name in list(class_stats.keys()):
            match = re.search(r'(\d+)', str(cls_name))
            if match:
                cls_num = int(match.group(1))
                if cls_num < 1 or cls_num > config.CLASS_COUNT:
                    invalid_classes.append(cls_name)
        if invalid_classes:
            for bad_cls in invalid_classes:
                cursor.execute("DELETE FROM scores WHERE exam_id = ? AND class = ?", (exam_id, bad_cls))
                del class_stats[bad_cls]
                logger.warning("过滤异常班级: exam_id=%s, class=%s", exam_id, bad_cls)
            # 回计有效记录数
            cursor.execute("SELECT COUNT(*) FROM scores WHERE exam_id = ?", (exam_id,))
            rows_inserted = cursor.fetchone()[0]
            warnings.append(
                f"检测到异常班级（非1-{config.CLASS_COUNT}班）：{', '.join(invalid_classes)}，已自动过滤，请检查Excel班级列数据"
            )

        conn.commit()
        conn.close()

        # 返回预览数据
        preview_df = df.head(10)

        class_summary = ""
        if class_stats:
            class_summary = f"涉及班级：{len(class_stats)}个（{', '.join(sorted(class_stats.keys()))}）"

        msg = f"✅ 数据导入成功！共{rows_inserted}条成绩记录"
        if class_stats:
            msg += f"，涉及{len(class_stats)}个班级"
        if warnings:
            msg += f"\n⚠️ 警告：{' | '.join(warnings)}"
        if anomalies:
            msg += f"\n🔴 发现{len(anomalies)}处异常数据，请检查"

        return True, msg, preview_df, class_stats

    except Exception as e:
        logger.warning("导入失败: %s", str(e), exc_info=True)
        return False, f"❌ 导入失败：{str(e)}", None, {}


def get_exam_list():
    """获取已保存的考试列表"""
    try:
        conn = sqlite3.connect(config.DB_PATH)
        df = pd.read_sql_query(
            "SELECT id, exam_name, exam_date, grade_name, created_at FROM exams ORDER BY exam_date DESC",
            conn
        )
        conn.close()
        return df
    except Exception as e:
        logger.warning("读取考试列表失败: %s", e, exc_info=True)
        return pd.DataFrame()


def delete_exam(exam_id):
    """删除指定考试及其所有成绩记录"""
    try:
        conn = sqlite3.connect(config.DB_PATH)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM scores WHERE exam_id = ?", (exam_id,))
        cursor.execute("DELETE FROM exams WHERE id = ?", (exam_id,))
        conn.commit()
        conn.close()
        logger.info("删除考试及其成绩: exam_id=%s", exam_id)
        return True
    except Exception as e:
        logger.warning("删除考试失败: exam_id=%s, error=%s", exam_id, e, exc_info=True)
        return False


def delete_student_subject_score(exam_id, student_id, subject):
    """删除指定学生在某次考试中某科目的成绩"""
    try:
        conn = sqlite3.connect(config.DB_PATH)
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM scores WHERE exam_id = ? AND student_id = ? AND subject = ?",
            (int(exam_id), str(student_id), str(subject))
        )
        conn.commit()
        conn.close()
        logger.info("删除单科成绩: exam_id=%s, student_id=%s, subject=%s", exam_id, student_id, subject)
        return True
    except Exception as e:
        logger.warning("删除单科成绩失败: %s", e, exc_info=True)
        return False


def get_scores_by_exam(exam_id, class_filter=None):
    """
    获取某次考试的成绩（宽格式）
    支持按班级过滤

    参数：
    - exam_id: 考试 ID
    - class_filter: 班级名称（如"八年级1班"），None=全部班级
    """
    try:
        conn = sqlite3.connect(config.DB_PATH)

        if class_filter:
            df = pd.read_sql_query(
                "SELECT student_id, student_name, class, subject, score FROM scores WHERE exam_id = ? AND class = ?",
                conn, params=(int(exam_id), class_filter)
            )
        else:
            df = pd.read_sql_query(
                "SELECT student_id, student_name, class, subject, score FROM scores WHERE exam_id = ?",
                conn, params=(int(exam_id),)
            )
        conn.close()

        if not df.empty:
            if df['student_name'].isna().any():
                df['student_name'] = df['student_name'].fillna(df['student_id'])

            pivot_df = df.pivot_table(
                index=['student_id', 'student_name', 'class'],
                columns='subject',
                values='score',
                aggfunc='first'
            ).reset_index()

            pivot_df.columns = [str(c) for c in pivot_df.columns]
            return pivot_df
        return pd.DataFrame()
    except Exception as e:
        logger.warning("读取成绩失败: %s", e, exc_info=True)
        return pd.DataFrame()


def get_class_list(exam_id=None):
    """
    获取所有班级列表
    如果指定 exam_id，则返回该次考试涉及的所有班级
    """
    try:
        conn = sqlite3.connect(config.DB_PATH)
        if exam_id:
            df = pd.read_sql_query(
                "SELECT DISTINCT class FROM scores WHERE exam_id = ? AND class != '' ORDER BY class",
                conn, params=(int(exam_id),)
            )
        else:
            df = pd.read_sql_query(
                "SELECT DISTINCT class FROM scores WHERE class != '' ORDER BY class",
                conn
            )
        conn.close()
        classes = df['class'].tolist() if not df.empty else []
        return classes
    except Exception as e:
        logger.warning("获取班级列表失败: %s", e, exc_info=True)
        return []


def get_exam_classes_summary(exam_id):
    """
    获取某次考试的班级统计摘要
    返回：{班级名: 学生人数}
    """
    try:
        conn = sqlite3.connect(config.DB_PATH)
        df = pd.read_sql_query(
            "SELECT class, COUNT(DISTINCT student_id) as student_count FROM scores WHERE exam_id = ? AND class != '' GROUP BY class ORDER BY class",
            conn, params=(int(exam_id),)
        )
        conn.close()
        return dict(zip(df['class'], df['student_count'])) if not df.empty else {}
    except Exception as e:
        logger.warning("获取班级统计摘要失败: %s", e, exc_info=True)
        return {}


def get_scores_by_exam_wide(exam_id, class_filter=None):
    """获取宽格式成绩，用于分析（兼容旧 API）"""
    return get_scores_by_exam(exam_id, class_filter)


def migrate_old_data():
    """
    迁移旧数据：为没有班级字段的旧记录设置默认班级
    通常在数据库升级后调用
    """
    try:
        conn = sqlite3.connect(config.DB_PATH)
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE scores SET class = ? WHERE class IS NULL OR class = ''",
            (config.DEFAULT_CLASS,)
        )
        conn.commit()
        affected = cursor.rowcount
        conn.close()
        logger.info("旧数据迁移完成，更新 %d 条记录", affected)
        return affected
    except Exception as e:
        logger.warning("旧数据迁移失败: %s", e, exc_info=True)
        return 0


def batch_scores(conn, exam_ids, class_filter=None, student_id=None):
    """批量查询成绩，消除 N+1 查询（analyzer / warning 共用）"""
    if not exam_ids:
        return pd.DataFrame()
    ph = ",".join(["?"] * len(exam_ids))
    params = list(exam_ids)
    sql = ("SELECT exam_id, student_id, student_name, class, subject, score "
           "FROM scores WHERE exam_id IN ({})").format(ph)
    if class_filter:
        sql += " AND class = ?"; params.append(class_filter)
    if student_id:
        sql += " AND student_id = ?"; params.append(student_id)
    return pd.read_sql_query(sql, conn, params=params)


if __name__ == "__main__":
    # 模块独立测试入口
    pass
