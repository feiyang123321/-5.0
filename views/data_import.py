"""
数据导入页面 — 班级学情分析系统 v6.0
"""
import streamlit as st
import pandas as pd
from datetime import datetime
from io import BytesIO

import config
from modules import data_loader


def render(grade_filter=None):
    """渲染数据导入页面（v6.0：支持年级选择）"""
    st.title("📥 成绩数据导入")

    # 年级选择
    if grade_filter:
        st.caption(f"📚 当前年级：{grade_filter}")
    else:
        st.caption("📚 当前年级：全年级")

    with st.expander("💡 使用说明", expanded=(not config.df_ok(data_loader.get_exam_list()))):
        st.markdown("""
        **流程：** 下载模板 → 按格式填写 → 上传导入
        - 必须包含「学号」「姓名」列，可选「班级」列
        - 成绩列名与科目名对应（语文、数学、英语…）
        - 缺考留空即可
        """)

    # 下载模板
    st.subheader("📄 下载模板")
    col_dl1, col_dl2 = st.columns([1, 2])
    with col_dl1:
        template_data = {"年级": [grade_filter or "八年级", grade_filter or "八年级"],
                         "班级": ["5班", "6班"],
                         "学号": ["2024001", "2024002"],
                         "姓名": ["示例学生1", "示例学生2"]}
        for subj in config.SUBJECTS:
            fs = config.FULL_SCORES.get(subj, 100)
            template_data[subj] = [f"（0-{fs}）", f"（0-{fs}）"]
        template_df = pd.DataFrame(template_data)
        buffer = BytesIO()
        template_df.to_excel(buffer, index=False, engine="openpyxl")
        st.download_button(
            "⬇️ 下载 Excel 模板",
            data=buffer.getvalue(),
            file_name="成绩导入模板.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            type="primary"
        )

    st.divider()

    # 上传成绩
    st.subheader("📤 上传成绩")
    uploaded = st.file_uploader("选择 Excel 文件（.xlsx / .xls）", type=["xlsx", "xls"])
    col_n1, col_n2 = st.columns(2)
    with col_n1:
        exam_name = st.text_input("考试名称", placeholder="如：2026年春季学期期中考试")
    with col_n2:
        exam_date = st.date_input("考试日期", value=datetime.now()).strftime("%Y-%m-%d")

    if uploaded and exam_name:
        if st.button("🚀 开始导入", type="primary", use_container_width=True):
            with st.spinner("正在导入数据..."):
                success, msg, ppreview_df, class_stats = data_loader.load_exam_data(
                    uploaded, exam_name, exam_date, grade=grade_filter
                )
            if success:
                st.success(msg)
                if ppreview_df is not None:
                    st.subheader("📋 数据预览（前10行）")
                    st.dataframe(ppreview_df, use_container_width=True)
                if class_stats:
                    st.subheader("📊 班级统计")
                    st.json(class_stats)
                st.rerun()
            else:
                st.error(msg)

    st.divider()

    # 历史考试
    st.subheader("📚 历史考试")
    exam_df = data_loader.get_exam_list()
    if exam_df is not None and len(exam_df) > 0:
        for _, row in exam_df.iterrows():
            col_e, col_d = st.columns([5, 1])
            with col_e:
                st.write(f"**{row['exam_name']}** — {row['exam_date']}")
            with col_d:
                if st.button("🗑️", key=f"del_exam_{row['id']}"):
                    data_loader.delete_exam(int(row["id"]))
                    st.rerun()
