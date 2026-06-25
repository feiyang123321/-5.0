"""
学情档案页面 — 班级学情分析系统 v5.0
"""
import streamlit as st
import pandas as pd

import config
from modules import data_loader, analyzer
from modules import ai_helper
from views._components import student_detail as _student_detail
from utils.logger import get_logger

logger = get_logger()


def render_student_view():
    """
    学生专属视图（在页面路由之前渲染，st.stop() 退出）
    对应原 app.py 第 241-351 行
    """
    st.title("📊 我的学情档案")
    student_name = st.session_state.get("user_display", "")
    student_class = st.session_state.get("user_class", "")

    exam_df = data_loader.get_exam_list()
    if not config.df_ok(exam_df):
        st.warning("暂无成绩数据，请联系班主任")
        st.stop()

    latest_id = exam_df.iloc[0]["id"]
    latest_scores = data_loader.get_scores_by_exam(latest_id, student_class)
    subjects = [c for c in latest_scores.columns
                if c not in ["student_id", "student_name", "class"]]

    if not config.df_ok(latest_scores) or student_name not in latest_scores["student_name"].values:
        st.info(f"未找到 {student_name} 的成绩数据")
        st.stop()

    stu_row = latest_scores[latest_scores["student_name"] == student_name].iloc[0]
    all_exam_ids = exam_df["id"].tolist()
    subjects = [c for c in latest_scores.columns if c not in ["student_id", "student_name", "class"]]
    _student_detail(stu_row, subjects, latest_scores, all_exam_ids, show_ai_btn=True)

    st.stop()


def render(latest_exam_id, class_filter, grade_filter=None):
    """渲染学情档案页面（v6.0：支持年级/班级/学生三级）"""
    st.title("👤 学情档案")
    df = data_loader.get_scores_by_exam(latest_exam_id, class_filter)
    if not config.df_ok(df):
        st.warning("无数据")
        return

    subjects = [c for c in df.columns if c not in ["student_id", "student_name", "class"]]

    # 搜索框用于筛选
    search_name = st.text_input("🔍 搜索学生姓名", placeholder="输入姓名筛选...")
    students = df[["student_id", "student_name", "class"]].drop_duplicates()
    if search_name:
        students = students[students["student_name"].str.contains(search_name, na=False)]

    if not config.df_ok(students):
        st.info("未找到匹配学生")
        return

    st.caption(f"共 {len(students)} 名学生")

    # 下拉选择框
    student_labels = [f"{r['student_name']} ({r.get('class', '')})" for _, r in students.iterrows()]
    selected_label = st.selectbox("👤 选择学生", student_labels)

    if selected_label:
        idx = student_labels.index(selected_label)
        stu = students.iloc[idx]
        stu_row_df = df[df["student_id"] == stu["student_id"]]
        if config.df_ok(stu_row_df):
            st.divider()
            all_ids = data_loader.get_exam_list()["id"].tolist() if config.df_ok(data_loader.get_exam_list()) else None
            _student_detail(stu_row_df.iloc[0], subjects, df, all_ids, show_ai_btn=True)
