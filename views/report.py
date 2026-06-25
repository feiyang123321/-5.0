"""
报告导出页面 — 班级学情分析系统 v6.0
支持年级/班级/学生三级报告导出
"""
import streamlit as st
import os

import config
from modules import report_gen, data_loader
from utils.logger import get_logger

logger = get_logger()


def render(latest_exam_id, all_exam_ids, class_filter, grade_filter=None):
    """渲染报告导出页面（v6.0：支持年级/班级/学生三级）"""
    st.title("📤 报告导出")

    # v6.0: 三级报告导出（年级 → 班级 → 学生）
    col_g, col_c, col_s = st.columns(3)

    # 年级学情报告
    with col_g:
        st.subheader("🏫 年级报告")
        st.caption("全年级班级汇总对比")
        gr = grade_filter if grade_filter else "全年级"
        if st.button("生成年级学情报告", type="primary", use_container_width=True, key="btn_grade_rpt"):
            if not grade_filter:
                st.warning("请先在侧边栏选择一个年级")
            else:
                with st.spinner("正在生成年级报告..."):
                    try:
                        report_path = report_gen.generate_grade_report_by_exam(
                            latest_exam_id, all_exam_ids, grade_filter
                        )
                        st.success("✅ 年级报告已生成")
                        with open(report_path, "rb") as f:
                            st.download_button(
                                "⬇️ 下载年级报告",
                                data=f.read(),
                                file_name=os.path.basename(report_path),
                                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                key="dl_grade"
                            )
                    except Exception as e:
                        logger.warning("年级报告生成失败: %s", e, exc_info=True)
                        st.error(f"生成失败: {e}")

    # 班级学情分析报告
    with col_c:
        st.subheader("📊 班级报告")
        st.caption("单班详细分析")
        # v6.0 修复：必须选了具体班级才能生成班级报告
        _has_class = bool(class_filter and class_filter != "全年级")
        _btn_disabled = not _has_class
        if not _has_class:
            st.info("💡 请在侧边栏选择一个具体班级")
        if st.button("生成班级学情报告", type="primary", use_container_width=True,
                     key="btn_class_rpt", disabled=_btn_disabled):
            with st.spinner("正在生成班级报告..."):
                try:
                    report_path = report_gen.generate_class_report_by_exam(
                        latest_exam_id, all_exam_ids,
                        class_filter if class_filter != "全年级" else None,
                        grade_filter=grade_filter  # v6.0: 传 grade_filter 用于 scope_name 回退
                    )
                    st.success("✅ 班级报告已生成")
                    with open(report_path, "rb") as f:
                        st.download_button(
                            "⬇️ 下载班级报告",
                            data=f.read(),
                            file_name=os.path.basename(report_path),
                            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            key="dl_class"
                        )
                except Exception as e:
                    logger.warning("班级报告生成失败: %s", e, exc_info=True)
                    st.error(f"生成失败: {e}")

    # 家长通知书
    with col_s:
        st.subheader("📝 学生通知书")
        st.caption("单个学生家长通知")
        df_stu = data_loader.get_scores_by_exam(
            latest_exam_id, class_filter if class_filter != "全年级" else None
        )
        if config.df_ok(df_stu):
            student_names = df_stu["student_name"].unique().tolist()
            sel_student = st.selectbox("选择学生", student_names, key="sel_stu_report")
            if st.button("生成家长通知书", type="primary", use_container_width=True, key="btn_stu_rpt"):
                with st.spinner("正在生成..."):
                    try:
                        rep_path = report_gen.generate_student_report(latest_exam_id, sel_student)
                        st.success("✅ 通知书已生成")
                        with open(rep_path, "rb") as f:
                            st.download_button(
                                "⬇️ 下载通知书",
                                data=f.read(),
                                file_name=os.path.basename(rep_path),
                                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                key="dl_student"
                            )
                    except Exception as e:
                        logger.warning("通知书生成失败: %s", e, exc_info=True)
                        st.error(f"生成失败: {e}")
        else:
            st.info("暂无学生数据")
