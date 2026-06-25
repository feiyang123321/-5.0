"""
报告生成模块 - 班级学情分析系统 v5.0

修复内容：
  - 删除 sys.path.append hack，使用标准导入
  - 修复 AI 空内容 Bug（AI 返回 None/空串时正确回退）
  - AI 调用超过 30 秒自动回退到模板
  - 统一通过 ai_providers 调用 AI
"""

import os
import traceback
from datetime import datetime

import pandas as pd

from utils.logger import get_logger
from modules import ai_providers

logger = get_logger()

# 延迟导入 python-docx，未安装时不阻塞模块加载
try:
    from docx import Document
    from docx.shared import Inches, Pt, Cm, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml.ns import qn

    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False

    # 占位，使类型注解不报错
    def Document(*a, **kw):
        raise ImportError("python-docx 未安装")

    class _Placeholder:
        pass

    Pt = Cm = RGBColor = WD_ALIGN_PARAGRAPH = WD_TABLE_ALIGNMENT = qn = _Placeholder()


# ==================== 导出目录确保 ====================

def _ensure_exports_dir():
    """确保导出目录存在，返回路径"""
    import config

    path = getattr(config, "EXPORTS_DIR", "")
    if not path:
        path = os.path.join(getattr(config, "BASE_DIR", "."), "exports")
    os.makedirs(path, exist_ok=True)
    return path


# ==================== 家长通知书 ====================

def generate_parent_notice(student_name, student_scores, class_avg, warning_list,
                            exam_name, school_name, class_name, teacher_name, notice_date):
    """
    生成单个学生的家长通知书（Word 格式）

    返回：(success: bool, message: str, filepath: str | None)
    """
    if not HAS_DOCX:
        return False, "python-docx 未安装，请运行 pip install python-docx", None

    try:
        doc = Document()

        # 页边距
        section = doc.sections[0]
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(2.5)
        section.top_margin = Cm(2.5)
        section.bottom_margin = Cm(2.5)

        # 标题
        title_p = doc.add_paragraph()
        title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = title_p.add_run("学生学情反馈通知书")
        run.font.size = Pt(18)
        run.font.bold = True
        run.font.name = "黑体"
        run.element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")

        subtitle = doc.add_paragraph()
        subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
        subtitle.add_run(f"{school_name}  {class_name}").font.size = Pt(12)

        doc.add_paragraph()

        # 收件人
        p_to = doc.add_paragraph()
        p_to.add_run(f"{student_name} 同学家长：").font.size = Pt(11)

        # 正文
        p_intro = doc.add_paragraph()
        p_intro.add_run(
            f"    您好！以下是{student_name}同学在【{exam_name}】中的成绩情况"
            f"及学习建议，请您阅读后配合学校对孩子进行针对性辅导。"
        ).font.size = Pt(11)

        doc.add_paragraph()

        # 成绩表格
        doc.add_heading("一、本次考试成绩", level=2)
        subj_list = list(student_scores.keys())
        table = doc.add_table(rows=len(subj_list) + 2, cols=4)
        table.style = "Table Grid"

        # 表头
        headers = ["科目", "得分", "班级均分", "差距"]
        for i, h in enumerate(headers):
            cell = table.rows[0].cells[i]
            cell.text = h
            for para in cell.paragraphs:
                para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in para.runs:
                    run.font.bold = True
                    run.font.size = Pt(10)

        total_score = 0
        total_avg = 0
        for row_idx, (subj, score) in enumerate(student_scores.items(), 1):
            avg = class_avg.get(subj, 0)
            diff = round(score - avg, 1)
            total_score += score
            total_avg += avg
            row_vals = [
                subj,
                str(int(score)),
                str(avg),
                f"{'+' if diff >= 0 else ''}{diff}",
            ]
            for col_idx, val in enumerate(row_vals):
                cell = table.rows[row_idx].cells[col_idx]
                cell.text = val
                for para in cell.paragraphs:
                    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for run in para.runs:
                        run.font.size = Pt(10)
                        if col_idx == 3 and diff < 0:
                            run.font.color.rgb = RGBColor(0xCC, 0x00, 0x00)

        # 合计行
        total_row = table.rows[-1]
        total_diff = round(total_score - total_avg, 1)
        total_cells = [
            "合计",
            str(int(total_score)),
            str(round(total_avg, 1)),
            f"{'+' if total_diff >= 0 else ''}{total_diff}",
        ]
        for col_idx, val in enumerate(total_cells):
            cell = total_row.cells[col_idx]
            cell.text = val
            for para in cell.paragraphs:
                para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in para.runs:
                    run.font.bold = True
                    run.font.size = Pt(10)

        doc.add_paragraph()

        # 预警信息（支持 DataFrame 或 list 类型）
        if warning_list is not None:
            is_dataframe = hasattr(warning_list, "iterrows")
            is_list = isinstance(warning_list, list) and len(warning_list) > 0
            if is_dataframe or is_list:
                doc.add_heading("二、关注事项", level=2)
                if is_dataframe:
                    for _, row in warning_list.iterrows():
                        p_w = doc.add_paragraph()
                        level_icon = {
                            "红色": "【紧急】",
                            "黄色": "【关注】",
                            "绿色": "【提示】",
                        }.get(row.get("预警等级", ""), "【提示】")
                        run_w = p_w.add_run(
                            f"  {level_icon} {row.get('预警类型', '')}：{row.get('预警描述', '')}"
                        )
                        run_w.font.size = Pt(11)
                        if row.get("预警等级") == "红色":
                            run_w.font.color.rgb = RGBColor(0xCC, 0x00, 0x00)
                else:
                    # list of strings
                    for desc in warning_list:
                        p_w = doc.add_paragraph()
                        run_w = p_w.add_run(f"  【关注】 {desc}")
                        run_w.font.size = Pt(11)
                doc.add_paragraph()

        # 建议
        doc.add_heading("三、家长配合建议", level=2)
        suggestions = [
            "请每日关注孩子的作业完成情况，及时督促复习当天课程内容",
            "与孩子沟通学习遇到的困难，鼓励其主动向老师请教",
            "保证孩子充足的睡眠和休息，避免因疲劳影响学习效率",
            "如有疑问，请随时与班主任或任课教师联系沟通",
        ]
        for s in suggestions:
            p = doc.add_paragraph(f"  ● {s}")
            for run in p.runs:
                run.font.size = Pt(11)

        doc.add_paragraph()

        # 落款
        p_sign = doc.add_paragraph()
        p_sign.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p_sign.add_run(f"班主任：{teacher_name}").font.size = Pt(11)

        p_date = doc.add_paragraph()
        p_date.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p_date.add_run(f"{notice_date}").font.size = Pt(11)

        # 保存
        exports_dir = _ensure_exports_dir()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"家长通知书_{student_name}_{timestamp}.docx"
        filepath = os.path.join(exports_dir, filename)
        doc.save(filepath)

        return True, f"家长通知书已生成：{filename}", filepath

    except Exception as e:
        logger.error(f"生成家长通知书失败：{e}")
        logger.error(traceback.format_exc())
        return False, f"生成失败：{str(e)}", None


# ==================== 完整 Word 报告 ====================

def generate_word_report(overview_df, ranking_df, warning_df, warning_students,
                          ai_analysis=None, exam_name="", exam_date="",
                          anonymize=None, warning_analysis="", scope_name=None):
    """
    生成完整的 Word 分析报告。

    参数：
        overview_df:       班级概况数据
        ranking_df:        学生排名数据
        warning_df:        预警详细数据
        warning_students:   预警学生列表（DataFrame）
        ai_analysis:       AI 分析文本（若为 None，则自动调用 AI 或模板）
        exam_name:         考试名称
        exam_date:         考试日期
        anonymize:         是否脱敏（None 则用配置默认值）
        warning_analysis:  预警分析文本
        scope_name:        范围名称（如"八年级1班"或"全八年级"）

    返回：(success: bool, message: str, filepath: str | None)
    """
    if not HAS_DOCX:
        return False, "python-docx 未安装，请运行 pip install python-docx", None

    import config

    if anonymize is None:
        anonymize = getattr(config, "AUTO_ANONYMIZE", False)

    # ---- 修复 AI 空内容 Bug：ai_analysis 为 None/空时自动生成 ----
    if not ai_analysis or not str(ai_analysis).strip():
        logger.info("AI 分析内容为空，自动生成（AI 或模板）")
        try:
            from modules.ai_helper import generate_class_analysis

            ai_analysis = generate_class_analysis(overview_df, exam_name)
        except Exception as e:
            logger.warning(f"自动生成班级分析失败：{e}")
            ai_analysis = ""

    if not warning_analysis or not str(warning_analysis).strip():
        try:
            from modules.ai_helper import generate_warning_report

            warning_analysis = generate_warning_report(
                warning_df, overview_df, exam_name
            )
        except Exception as e:
            logger.warning(f"自动生成预警分析失败：{e}")
            warning_analysis = ""

    try:
        doc = Document()

        # ===== 样式设置 =====
        style = doc.styles["Normal"]
        style.font.name = "宋体"
        style.font.size = Pt(11)
        style.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

        # ===== 封面标题 =====
        title = doc.add_heading(level=0)
        run = title.add_run(f"{exam_name}")
        run.font.name = "黑体"
        run.font.size = Pt(22)
        run.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
        run.element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        subtitle = doc.add_paragraph()
        subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = subtitle.add_run("班级学情分析报告")
        run.font.name = "黑体"
        run.font.size = Pt(16)
        run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
        run.element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")

        # 范围说明
        if scope_name:
            scope_p = doc.add_paragraph()
            scope_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = scope_p.add_run(f"分析范围：{scope_name}")
            run.font.name = "宋体"
            run.font.size = Pt(11)
            run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
            run.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

        # 日期
        info = doc.add_paragraph()
        info.alignment = WD_ALIGN_PARAGRAPH.CENTER
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        info.add_run(f"考试日期：{exam_date}    报告生成时间：{now_str}").font.size = Pt(
            10
        )

        if anonymize:
            note = doc.add_paragraph()
            note.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = note.add_run("（本报告已脱敏处理，姓名已替换为学号）")
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(0x99, 0x99, 0x99)

        doc.add_page_break()

        # ===== 第一部分：班级整体分析 =====
        doc.add_heading("一、班级整体分析", level=1)

        if not overview_df.empty:
            total_row = overview_df[overview_df["科目"] == "总分"]
            if not total_row.empty:
                t = total_row.iloc[0]
                p = doc.add_paragraph()
                p.add_run(
                    f"本次考试全班参考{int(t['参考人数'])}人，"
                    f"总分平均分{t['平均分']}分（满分{int(t['满分'])}），"
                    f"最高分{int(t['最高分'])}分，最低分{int(t['最低分'])}分，"
                    f"中位数{t['中位数']}分，标准差{t['标准差']}。"
                    f"优秀率{t['优秀率(%)']}%，良好率{t['良好率(%)']}%，"
                    f"及格率{t['及格率(%)']}%，不及格{int(t['不及格人数'])}人。"
                )

            # 各科统计表格
            doc.add_heading("各科统计指标", level=2)
            subj_data = overview_df[overview_df["科目"] != "总分"]

            if not subj_data.empty:
                headers = [
                    "科目", "平均分", "最高分", "最低分",
                    "优秀率(%)", "及格率(%)", "不及格人数",
                ]
                available_cols = [c for c in headers if c in subj_data.columns]
                table = doc.add_table(
                    rows=len(subj_data) + 1, cols=len(available_cols)
                )
                table.style = "Table Grid"
                table.alignment = WD_TABLE_ALIGNMENT.CENTER

                for i, h in enumerate(available_cols):
                    cell = table.rows[0].cells[i]
                    cell.text = h
                    for para in cell.paragraphs:
                        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        for run in para.runs:
                            run.font.bold = True
                            run.font.size = Pt(9)

                for row_idx, (_, row) in enumerate(subj_data.iterrows(), 1):
                    for col_idx, col in enumerate(available_cols):
                        cell = table.rows[row_idx].cells[col_idx]
                        val = row[col]
                        # 格式化数值
                        try:
                            num = float(val)
                            cell.text = str(int(num)) if num == int(num) else str(num)
                        except (ValueError, TypeError):
                            cell.text = str(val)
                        for para in cell.paragraphs:
                            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                            for run in para.runs:
                                run.font.size = Pt(9)

        doc.add_page_break()

        # ===== 第二部分：AI 智能分析 =====
        doc.add_heading("二、AI 智能分析", level=1)

        if ai_analysis and str(ai_analysis).strip():
            p = doc.add_paragraph()
            run = p.add_run("以下内容由 AI 大模型自动生成，仅供参考。")
            run.font.color.rgb = RGBColor(0x99, 0x99, 0x99)

            _write_text_to_doc(doc, ai_analysis)
        else:
            doc.add_paragraph("（AI 分析内容暂不可用，请配置 AI 接口后重新生成）")

        doc.add_page_break()

        # ===== 第三部分：预警学生分析 =====
        doc.add_heading("三、预警学生分析", level=1)

        if warning_students is not None and not warning_students.empty:
            p = doc.add_paragraph()
            p.add_run(f"本次分析共识别出{len(warning_students)}名预警学生。")

            # 预警学生表格
            table_cols = ["学号", "姓名" if not anonymize else "学号", "预警等级", "涉及类型"]
            table = doc.add_table(
                rows=len(warning_students) + 1, cols=len(table_cols)
            )
            table.style = "Table Grid"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER

            for i, h in enumerate(table_cols):
                cell = table.rows[0].cells[i]
                cell.text = h
                for para in cell.paragraphs:
                    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for run in para.runs:
                        run.font.bold = True
                        run.font.size = Pt(9)

            for row_idx, (_, row) in enumerate(warning_students.iterrows(), 1):
                name = str(row.get("student_name", ""))
                if anonymize:
                    name = str(row.get("student_id", ""))
                values = [
                    str(row.get("student_id", "")),
                    name,
                    str(row.get("最高等级", "")),
                    str(row.get("预警类型列表", "")),
                ]
                for col_idx, val in enumerate(values):
                    cell = table.rows[row_idx].cells[col_idx]
                    cell.text = val
                    for para in cell.paragraphs:
                        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        for run in para.runs:
                            run.font.size = Pt(9)

            # 红色预警详情
            if warning_df is not None and not warning_df.empty:
                red_df = warning_df[warning_df["预警等级"] == "红色"]
                if not red_df.empty:
                    doc.add_heading("紧急关注（红色预警）", level=2)
                    for _, row in red_df.iterrows():
                        name = str(row.get("student_name", ""))
                        if anonymize:
                            name = str(row.get("student_id", ""))
                        p = doc.add_paragraph()
                        run = p.add_run(
                            f"● {name}：{row.get('预警描述', '')}"
                        )
                        run.font.color.rgb = RGBColor(0xCC, 0x00, 0x00)
        else:
            doc.add_paragraph("本次分析未发现预警学生，班级整体状况良好。")

        # 预警 AI 分析文字
        if warning_analysis and str(warning_analysis).strip():
            doc.add_heading("预警干预建议（AI 生成）", level=2)
            p = doc.add_paragraph()
            run = p.add_run(
                "以下干预建议由 AI 大模型基于预警数据自动生成，仅供参考。"
            )
            run.font.color.rgb = RGBColor(0x99, 0x99, 0x99)
            _write_text_to_doc(doc, warning_analysis)

        doc.add_page_break()

        # ===== 第四部分：学生排名 =====
        doc.add_heading("四、学生成绩排名", level=1)

        if ranking_df is not None and not ranking_df.empty:
            # 前10名
            doc.add_heading("前10名", level=2)
            _write_ranking_table(doc, ranking_df.head(10), anonymize)

            # 后10名
            doc.add_heading("后10名（需重点关注）", level=2)
            _write_ranking_table(doc, ranking_df.tail(10), anonymize)

        # ===== 页脚 =====
        doc.add_paragraph()
        doc.add_paragraph()
        footer = doc.add_paragraph()
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = footer.add_run("本报告由「班级学情智能分析与预警系统」自动生成")
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(0x99, 0x99, 0x99)

        ai_note = doc.add_paragraph()
        ai_note.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = ai_note.add_run("AI 分析内容由大模型生成，仅供参考")
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(0x99, 0x99, 0x99)

        # ===== 保存文件 =====
        exports_dir = _ensure_exports_dir()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"学情分析报告_{exam_name}_{timestamp}.docx"
        filepath = os.path.join(exports_dir, filename)

        doc.save(filepath)
        logger.info(f"报告已生成：{filepath}")
        return True, f"报告已生成：{filename}", filepath

    except Exception as e:
        logger.error(f"报告生成异常：{e}")
        logger.error(traceback.format_exc())
        return False, f"报告生成异常：{str(e)}", None


# ==================== 内部工具函数 ====================

def _write_text_to_doc(doc, text):
    """
    将纯文本按 Markdown 风格写入 Word 文档。
    修复：逐段检查，避免空内容被静默跳过。
    """
    if not text or not str(text).strip():
        doc.add_paragraph("（内容为空）")
        return

    for raw_line in str(text).split("\n"):
        line = raw_line.strip()
        if not line:
            doc.add_paragraph()
        elif line.startswith("## "):
            doc.add_heading(line[3:], level=2)
        elif line.startswith("### "):
            doc.add_heading(line[4:], level=3)
        elif line.startswith("**") and line.endswith("**") and len(line) > 4:
            p = doc.add_paragraph()
            run = p.add_run(line[2:-2])
            run.font.bold = True
        else:
            p = doc.add_paragraph(line)
            for run in p.runs:
                run.font.size = Pt(11)


def _write_ranking_table(doc, df, anonymize=False):
    """写入排名表格（前10 / 后10 通用）"""
    cols_to_show = ["班级排名", "student_name", "总分"]
    cols_to_show = [c for c in cols_to_show if c in df.columns]

    if not cols_to_show:
        doc.add_paragraph("（排名数据不完整，无法生成表格）")
        return

    display_headers = ["排名", "姓名" if not anonymize else "学号", "总分"]
    n_cols = min(len(cols_to_show), len(display_headers))

    table = doc.add_table(rows=min(11, len(df) + 1), cols=n_cols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    for i in range(n_cols):
        cell = table.rows[0].cells[i]
        cell.text = display_headers[i]
        for para in cell.paragraphs:
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in para.runs:
                run.font.bold = True
                run.font.size = Pt(9)

    for row_idx, (_, row) in enumerate(df.iterrows(), 1):
        name = str(row.get("student_name", ""))
        if anonymize:
            name = str(row.get("student_id", ""))
        rank_val = row.get("班级排名", row_idx)
        total_val = row.get("总分", 0)

        values = [
            str(int(float(rank_val))) if pd.notna(rank_val) else str(row_idx),
            name,
            str(int(float(total_val))) if pd.notna(total_val) else "0",
        ]
        for col_idx in range(n_cols):
            cell = table.rows[row_idx].cells[col_idx]
            cell.text = values[col_idx] if col_idx < len(values) else ""
            for para in cell.paragraphs:
                para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in para.runs:
                    run.font.size = Pt(9)


# ==================== AI 报告生成（带超时）====================

def generate_class_report(overview_df, ranking_df, warning_df,
                           exam_name, exam_date, timeout=30):
    """
    生成班级报告（含 AI 分析）。

    AI 调用超过 timeout 秒自动回退到模板，不会阻塞。
    返回：(ai_analysis: str, warning_analysis: str, layer_used: str)
    """
    import config

    anonymize = getattr(config, "AUTO_ANONYMIZE", False)

    # ---- AI 班级分析（带超时）----
    ai_analysis = ""
    layer_used = "template"

    result = ai_providers.call_ai_with_timeout(
        _build_report_prompt(overview_df, exam_name),
        system_prompt="你是一位经验丰富的初中教学数据分析师。",
        temperature=0.7,
        timeout=timeout,
    )

    if result:
        ai_analysis = result
        layer_used = "ai"
    else:
        # 回退到模板（通过 ai_helper）
        try:
            from modules.ai_helper import generate_class_analysis

            ai_analysis = generate_class_analysis(overview_df, exam_name)
        except Exception as e:
            logger.warning(f"模板班级分析失败：{e}")
            ai_analysis = ""

    # ---- AI 预警分析（带超时）----
    warning_analysis = ""
    wr_result = ai_providers.call_ai_with_timeout(
        _build_warning_prompt(warning_df, exam_name),
        system_prompt="你是一位经验丰富的初中教学数据分析师。",
        temperature=0.7,
        timeout=timeout,
    )

    if wr_result:
        warning_analysis = wr_result
    else:
        try:
            from modules.ai_helper import generate_warning_report

            warning_analysis = generate_warning_report(
                warning_df, overview_df, exam_name
            )
        except Exception as e:
            logger.warning(f"模板预警分析失败：{e}")
            warning_analysis = ""

    return ai_analysis, warning_analysis, layer_used


def _build_report_prompt(overview_df, exam_name):
    """为 generate_class_report 构造 Prompt"""
    data_summary = f"考试名称：{exam_name}\n"
    cols = ["科目", "平均分", "最高分", "最低分", "优秀率(%)", "及格率(%)", "标准差"]
    available = [c for c in cols if c in overview_df.columns]
    data_summary += overview_df[available].to_string(index=False)

    return f"""请根据以下班级成绩数据进行分析，从以下维度给出专业点评：

{data_summary}

请按以下结构输出分析报告（每段2-3句话）：
1. **整体表现**
2. **优势科目**
3. **薄弱科目**
4. **教学建议**
5. **关注重点**

注意：用数据说话，引用具体数字。"""


def _build_warning_prompt(warning_df, exam_name):
    """为 generate_class_report 构造预警分析 Prompt"""
    total = len(warning_df)
    red_count = len(warning_df[warning_df["预警等级"] == "红色"]) if total > 0 else 0
    yellow_count = len(warning_df[warning_df["预警等级"] == "黄色"]) if total > 0 else 0

    return f"""请根据以下预警数据生成一份班级预警分析报告：

考试：{exam_name}
预警总人数：{total}
  红色预警：{red_count}人
  黄色预警：{yellow_count}人

请按以下结构输出：
1. **预警概况**
2. **紧急关注**
3. **普遍问题**
4. **干预策略**
5. **跟踪计划**"""


# ==================== 便捷函数（供 app.py 直接调用）====================

def generate_class_report_by_exam(exam_id, exam_ids, class_filter=None, grade_filter=None):
    """
    便捷函数：接受考试ID（而非DataFrame），自动查询数据并生成班级报告。
    供 app.py 报告导出页面直接调用。

    参数：
        exam_id:       最新考试ID（整数）
        exam_ids:      所有考试ID列表（用于趋势分析）
        class_filter:  班级筛选（如"八年级1班"，None表示全年级）
        grade_filter:  年级筛选（如"八年级"，用于 class_filter 为空时确定分析范围）

    返回：
        filepath: 生成的 Word 报告路径
    """
    import config
    from modules import analyzer, warning, data_loader

    # v6.0 修复：班报必须有班级，没有班级则按年级过滤数据
    if not class_filter and grade_filter:
        # 按年级前缀过滤数据（年级内所有班级）
        all_scores = data_loader.get_scores_by_exam(exam_id)
        grade_info = config.get_grade_info(grade_filter)
        prefix = grade_info.get("class_prefix", grade_filter)
        scores_df = all_scores[all_scores["class"].apply(
            lambda x: str(x).startswith(prefix)
        )]
    else:
        scores_df = data_loader.get_scores_by_exam(exam_id, class_filter)

    if scores_df.empty:
        raise ValueError("该考试没有成绩数据，无法生成报告")

    # 科目列表
    subjects = [c for c in scores_df.columns
                if c not in ["student_id", "student_name", "class"]]

    # 班级概况
    overview = analyzer.class_overview(scores_df, subjects)
    # 学生排名
    ranking = analyzer.student_ranking(scores_df, subjects)
    # 预警
    warnings_df = warning.run_all_warnings(
        exam_ids, scores_df, subjects, class_filter
    )

    # 考试名称
    exam_list = data_loader.get_exam_list()
    exam_name = ""
    exam_date = ""
    if not exam_list.empty:
        match = exam_list[exam_list["id"] == exam_id]
        if not match.empty:
            exam_name = match.iloc[0]["exam_name"]
            exam_date = match.iloc[0]["exam_date"]

    # v6.0 修复：scope_name 优先用 class_filter，回退用 grade_filter（而非硬编码 GRADE_NAME）
    scope_name = class_filter if class_filter else (grade_filter if grade_filter else "全年级")

    # 调用核心报告生成函数
    success, msg, filepath = generate_word_report(
        overview, ranking, warnings_df, warnings_df,
        ai_analysis=None,
        exam_name=exam_name,
        exam_date=exam_date,
        scope_name=scope_name,
    )
    if not success:
        raise RuntimeError(msg)
    return filepath


def generate_student_report(exam_id, student_name):
    """
    便捷函数：生成单个学生的家长通知书。
    供 app.py 报告导出页面直接调用。

    参数：
        exam_id:       考试ID（整数）
        student_name:   学生姓名（字符串）

    返回：
        filepath: 生成的 Word 通知书路径
    """
    import config
    from modules import analyzer, data_loader

    scores_df = data_loader.get_scores_by_exam(exam_id)
    if scores_df.empty:
        raise ValueError("该考试没有成绩数据")

    # 筛选该学生
    stu_df = scores_df[scores_df["student_name"] == student_name]
    if stu_df.empty:
        raise ValueError(f"未找到学生「{student_name}」的成绩")

    # 学生成绩字典
    subjects = [c for c in scores_df.columns
                if c not in ["student_id", "student_name", "class"]]
    student_scores = {s: float(stu_df.iloc[0][s]) for s in subjects if s in stu_df.columns}

    # 班级均分
    overview = analyzer.class_overview(scores_df, subjects)
    class_avg = {}
    for _, row in overview.iterrows():
        subj = row["科目"]
        if subj in subjects or subj == "总分":
            class_avg[subj] = float(row["平均分"])

    # 预警信息
    try:
        from modules import warning as _wn
        all_exam_ids = data_loader.get_exam_list()["id"].tolist() if not data_loader.get_exam_list().empty else []
        warnings_df = _wn.run_all_warnings(all_exam_ids, scores_df, subjects)
        stu_warnings = warnings_df[warnings_df["student_name"] == student_name]
        warning_list = stu_warnings["预警描述"].tolist() if not stu_warnings.empty else []
    except Exception:
        warning_list = []

    # 学校/班级信息
    school_name = config.SCHOOL_NAME
    class_name = stu_df.iloc[0].get("class", "")
    teacher_name = getattr(config, "TEACHER_NAME", "")
    notice_date = datetime.now().strftime("%Y年%m月%d日")

    exam_list = data_loader.get_exam_list()
    exam_name = ""
    if not exam_list.empty:
        match = exam_list[exam_list["id"] == exam_id]
        if not match.empty:
            exam_name = match.iloc[0]["exam_name"]

    success, msg, filepath = generate_parent_notice(
        student_name, student_scores, class_avg, warning_list,
        exam_name, school_name, class_name, teacher_name, notice_date,
    )
    if not success:
        raise RuntimeError(msg)
    return filepath


def generate_grade_report_by_exam(exam_id, all_exam_ids, grade_filter):
    """
    便捷函数：生成年级学情分析报告（含各班级汇总对比）。
    供 app.py 报告导出页面直接调用。

    参数：
        exam_id:       最新考试ID（整数）
        all_exam_ids:  所有考试ID列表（用于趋势）
        grade_filter:  年级名称（如"八年级"）

    返回：
        filepath: 生成的 Word 报告路径
    """
    import config
    from modules import analyzer, warning, data_loader

    from docx import Document
    from docx.shared import Inches, Pt, Cm, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml.ns import qn
    import pandas as pd

    # 获取考试信息
    exam_list = data_loader.get_exam_list()
    exam_name = grade_filter or "未知"
    exam_date = ""
    if config.df_ok(exam_list):
        match = exam_list[exam_list["id"] == exam_id]
        if not match.empty:
            exam_name = match.iloc[0]["exam_name"]
            exam_date = match.iloc[0]["exam_date"]

    # 获取该年级所有班级
    exam_classes = data_loader.get_class_list(exam_id)
    if grade_filter:
        grade_prefix = config.get_grade_info(grade_filter).get("class_prefix", grade_filter)
        grade_classes = sorted([c for c in exam_classes if c.startswith(grade_prefix)])
    else:
        grade_prefix = grade_filter or "全年级"
        grade_classes = sorted(exam_classes)

    if not grade_classes:
        raise ValueError(f"年级「{grade_filter}」没有班级数据")

    # 获取年级全部成绩 + 按班筛选
    all_scores = data_loader.get_scores_by_exam(exam_id)
    grade_scores = all_scores[all_scores["class"].isin(grade_classes)]

    if grade_scores.empty:
        raise ValueError("该年级没有成绩数据")

    subjects = [c for c in grade_scores.columns
                if c not in ["student_id", "student_name", "class"]]
    grade_overview = analyzer.class_overview(grade_scores, subjects)

    # ===== 预计算：班级对比数据 =====
    per_class_data = []
    for cls in grade_classes:
        cls_scores = all_scores[all_scores["class"] == cls]
        if cls_scores.empty:
            continue
        cls_ov = analyzer.class_overview(cls_scores, subjects)
        if config.df_ok(cls_ov):
            tr = cls_ov[cls_ov["科目"] == "总分"]
            if not tr.empty:
                t = tr.iloc[0]
                per_class_data.append({
                    "班级": cls, "参考人数": int(t["参考人数"]),
                    "均分": t["平均分"], "及格率": t["及格率(%)"],
                    "优秀率": t["优秀率(%)"], "最高分": int(t["最高分"]),
                    "最低分": int(t["最低分"]),
                    "_detail": cls_ov,
                })

    # 按均分排序
    per_class_data.sort(key=lambda x: -float(x["均分"]))

    # ===== 计算年级科目均分（用于班级与年级对比） =====
    grade_subj_avg = {}
    if config.df_ok(grade_overview):
        for _, r in grade_overview.iterrows():
            grade_subj_avg[r["科目"]] = float(r["平均分"])

    # ===== 年级排名 =====
    grade_ranking = analyzer.class_ranking_in_grade(exam_id) if hasattr(analyzer, 'class_ranking_in_grade') else None

    # ===== AI 年级分析 =====
    grade_ai_text = ""
    try:
        from modules.ai_helper import generate_grade_analysis
        # 构造简化的 per_class_summary 给 AI
        ai_class_summary = [
            {"班级": d["班级"], "人数": d["参考人数"], "均分": d["均分"],
             "及格率": f'{d["及格率"]}%', "优秀率": f'{d["优秀率"]}%'}
            for d in per_class_data
        ]
        grade_ai_text = generate_grade_analysis(grade_overview, ai_class_summary, exam_name)
    except Exception:
        logger.warning("年级AI分析生成失败", exc_info=True)

    # ===== 创建 Word 文档 =====
    doc = Document()

    # 页面设置
    section = doc.sections[0]
    section.left_margin = Cm(2.5)
    section.right_margin = Cm(2.5)
    section.top_margin = Cm(2.5)
    section.bottom_margin = Cm(2.5)

    # 正文样式
    style = doc.styles["Normal"]
    style.font.name = "宋体"
    style.font.size = Pt(11)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    # ===== 封面 =====
    title = doc.add_heading(f'{config.SCHOOL_NAME}', level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in title.runs:
        run.font.name = "黑体"
        run.font.size = Pt(22)
        run.element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")

    subtitle = doc.add_heading(f'{grade_filter}学情分析报告', level=1)
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in subtitle.runs:
        run.font.name = "黑体"
        run.font.size = Pt(16)
        run.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
        run.element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")

    info_p = doc.add_paragraph()
    info_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    info_p.add_run(
        f"考试：{exam_name}    日期：{exam_date}    生成时间：{now_str}"
    ).font.size = Pt(10)

    # 范围说明
    scope_p = doc.add_paragraph()
    scope_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = scope_p.add_run(f"分析范围：{grade_filter} · 共{len(grade_classes)}个班级")
    run.font.size = Pt(10)
    run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)

    doc.add_paragraph()

    # ===== 第一部分：年级整体概况 =====
    doc.add_heading("一、年级整体概况", level=1)

    if config.df_ok(grade_overview):
        total_rows = grade_overview[grade_overview["科目"] == "总分"]
        if not total_rows.empty:
            t = total_rows.iloc[0]
            p = doc.add_paragraph()
            p.add_run(
                f"全年级共{len(grade_classes)}个班级，{int(t['参考人数'])}名学生参加考试。\n"
                f"年级总分均分：{t['平均分']}分（满分{int(t['满分'])}分），"
                f"最高{int(t['最高分'])}分，最低{int(t['最低分'])}分，"
                f"中位数{t['中位数']}分，标准差{t['标准差']}。\n"
                f"年级及格率：{t['及格率(%)']}%，优秀率：{t['优秀率(%)']}%，"
                f"不及格{int(t['不及格人数'])}人。"
            ).font.size = Pt(11)

        # 各科年级均分表
        doc.add_heading("各科年级均分", level=2)
        subj_rows = grade_overview[grade_overview["科目"] != "总分"]
        if not subj_rows.empty:
            headers = ["科目", "平均分", "最高分", "最低分", "优秀率(%)", "及格率(%)", "不及格人数"]
            available = [c for c in headers if c in subj_rows.columns]
            table = doc.add_table(rows=len(subj_rows) + 1, cols=len(available))
            table.style = "Table Grid"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER

            for i, h in enumerate(available):
                cell = table.rows[0].cells[i]
                cell.text = h
                for para in cell.paragraphs:
                    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for run in para.runs:
                        run.font.bold = True
                        run.font.size = Pt(9)

            for row_idx, (_, row) in enumerate(subj_rows.iterrows(), 1):
                for col_idx, col in enumerate(available):
                    cell = table.rows[row_idx].cells[col_idx]
                    val = row[col]
                    try:
                        num = float(val)
                        cell.text = str(int(num)) if num == int(num) else str(num)
                    except (ValueError, TypeError):
                        cell.text = str(val)
                    for para in cell.paragraphs:
                        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        for run in para.runs:
                            run.font.size = Pt(9)
            doc.add_paragraph()

    doc.add_page_break()

    # ===== 第二部分：AI 智能分析 =====
    doc.add_heading("二、AI 智能分析", level=1)

    if grade_ai_text and str(grade_ai_text).strip():
        p = doc.add_paragraph()
        run = p.add_run("以下内容由 AI 大模型自动生成，仅供参考。")
        run.font.color.rgb = RGBColor(0x99, 0x99, 0x99)
        run.font.size = Pt(9)
        _write_text_to_doc(doc, grade_ai_text)
    else:
        doc.add_paragraph("（AI 分析暂不可用，请配置 AI 接口后重新生成）")

    doc.add_page_break()

    # ===== 第三部分：班级排名对比 =====
    doc.add_heading("三、班级总分排名", level=1)

    # 排名表格
    rank_headers = ["排名", "班级", "参考人数", "总分均分", "及格率(%)", "优秀率(%)", "最高分", "最低分"]
    if per_class_data:
        rank_table = doc.add_table(rows=len(per_class_data) + 1, cols=len(rank_headers))
        rank_table.style = "Table Grid"
        rank_table.alignment = WD_TABLE_ALIGNMENT.CENTER

        for i, h in enumerate(rank_headers):
            cell = rank_table.rows[0].cells[i]
            cell.text = h
            for para in cell.paragraphs:
                para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in para.runs:
                    run.font.bold = True
                    run.font.size = Pt(9)
            # 表头背景色
            shading = cell._element.get_or_add_tcPr()
            shd = shading.makeelement(qn("w:shd"), {
                qn("w:fill"): "4472C4", qn("w:val"): "clear"
            })
            shading.append(shd)

        for rank_idx, cd in enumerate(per_class_data, 1):
            vals = [str(rank_idx), cd["班级"], str(cd["参考人数"]),
                    str(cd["均分"]), f'{cd["及格率"]}%', f'{cd["优秀率"]}%',
                    str(cd["最高分"]), str(cd["最低分"])]
            for col_idx, val in enumerate(vals):
                cell = rank_table.rows[rank_idx].cells[col_idx]
                cell.text = val
                for para in cell.paragraphs:
                    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for run in para.runs:
                        run.font.size = Pt(9)
                # 第一名高亮
                if rank_idx == 1:
                    shading = cell._element.get_or_add_tcPr()
                    shd = shading.makeelement(qn("w:shd"), {
                        qn("w:fill"): "E2EFDA", qn("w:val"): "clear"
                    })
                    shading.append(shd)

        doc.add_paragraph()

    # 班级间差距分析
    if len(per_class_data) >= 2:
        best = per_class_data[0]
        worst = per_class_data[-1]
        gap = round(float(best["均分"]) - float(worst["均分"]), 1)
        p_gap = doc.add_paragraph()
        run = p_gap.add_run(
            f"班级间总分均分差距：{gap}分。"
            f"表现最好：{best['班级']}（均分{best['均分']}分），"
            f"需重点关注：{worst['班级']}（均分{worst['均分']}分）。"
        )
        run.font.size = Pt(11)
        if gap > 20:
            run = p_gap.add_run(f"\n⚠️ 班级间差距较大（>{20}分），建议深入分析差异原因并制定干预方案。")
            run.font.color.rgb = RGBColor(0xCC, 0x00, 0x00)
            run.font.size = Pt(11)

    doc.add_page_break()

    # ===== 第四部分：学科班级差距 =====
    doc.add_heading("四、各学科班级差距分析", level=1)
    doc.add_paragraph("下表展示各班级在各学科上与年级均分的差距（+表示高于年级均分，-表示低于）。")

    if per_class_data and grade_subj_avg:
        # 取所有科目（排除总分）
        subj_names = [s for s in subjects if s in grade_subj_avg and s != "总分"]
        if subj_names:
            gap_headers = ["班级"] + subj_names
            gap_table = doc.add_table(rows=len(per_class_data) + 1, cols=len(gap_headers))
            gap_table.style = "Table Grid"
            gap_table.alignment = WD_TABLE_ALIGNMENT.CENTER

            for i, h in enumerate(gap_headers):
                cell = gap_table.rows[0].cells[i]
                cell.text = h
                for para in cell.paragraphs:
                    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for run in para.runs:
                        run.font.bold = True
                        run.font.size = Pt(8)

            for row_idx, cd in enumerate(per_class_data, 1):
                detail = cd.get("_detail")
                cell = gap_table.rows[row_idx].cells[0]
                cell.text = cd["班级"]
                for para in cell.paragraphs:
                    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for run in para.runs:
                        run.font.size = Pt(8)

                for col_idx, subj in enumerate(subj_names, 1):
                    cell = gap_table.rows[row_idx].cells[col_idx]
                    cls_avg = None
                    if detail is not None:
                        s_row = detail[detail["科目"] == subj]
                        if not s_row.empty:
                            cls_avg = float(s_row.iloc[0]["平均分"])
                    if cls_avg is not None and subj in grade_subj_avg:
                        diff = round(cls_avg - grade_subj_avg[subj], 1)
                        cell.text = f"{'+' if diff >= 0 else ''}{diff}"
                        if diff < 0:
                            for para in cell.paragraphs:
                                para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                                for run in para.runs:
                                    run.font.color.rgb = RGBColor(0xCC, 0x00, 0x00)
                    else:
                        cell.text = "-"
                    for para in cell.paragraphs:
                        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        for run in para.runs:
                            run.font.size = Pt(8)
        doc.add_paragraph()

    doc.add_page_break()

    # ===== 第五部分：各班详细分析 =====
    doc.add_heading("五、各班详细分析", level=1)

    for cls in grade_classes:
        cls_scores = all_scores[all_scores["class"] == cls]
        if cls_scores.empty:
            continue

        doc.add_heading(f"{cls}", level=2)
        cls_overview = analyzer.class_overview(cls_scores, subjects)
        if config.df_ok(cls_overview):
            t_rows = cls_overview[cls_overview["科目"] == "总分"]
            if not t_rows.empty:
                t = t_rows.iloc[0]
                doc.add_paragraph(
                    f"参考{int(t['参考人数'])}人，总分均分{t['平均分']}分，"
                    f"及格率{t['及格率(%)']}%，优秀率{t['优秀率(%)']}%，"
                    f"最高{int(t['最高分'])}分，最低{int(t['最低分'])}分。"
                )

            subj = cls_overview[cls_overview["科目"] != "总分"]
            if not subj.empty:
                detail_headers = ["科目", "均分", "最高分", "最低分", "及格率", "优秀率"]
                available_dh = [c for c in detail_headers if c in subj.columns]
                tbl = doc.add_table(rows=len(subj) + 1, cols=len(available_dh))
                tbl.style = "Table Grid"
                tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

                for i, h in enumerate(available_dh):
                    cell = tbl.rows[0].cells[i]
                    cell.text = h
                    for para in cell.paragraphs:
                        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        for run in para.runs:
                            run.font.bold = True
                            run.font.size = Pt(9)

                for row_idx, (_, r) in enumerate(subj.iterrows(), 1):
                    for col_idx, col in enumerate(available_dh):
                        cell = tbl.rows[row_idx].cells[col_idx]
                        val = r[col]
                        try:
                            num = float(val)
                            cell.text = str(int(num)) if num == int(num) else str(num)
                        except (ValueError, TypeError):
                            cell.text = str(val)
                        for para in cell.paragraphs:
                            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                            for run in para.runs:
                                run.font.size = Pt(9)
                doc.add_paragraph()

    doc.add_page_break()

    # ===== 第六部分：预警汇总 =====
    doc.add_heading("六、预警汇总", level=1)
    try:
        warnings_df = warning.run_all_warnings(
            all_exam_ids, grade_scores, subjects, class_filter=None
        )
        if config.df_ok(warnings_df):
            warn_count = len(warnings_df)
            red_count = len(warnings_df[warnings_df["预警等级"] == "红色"])
            yellow_count = len(warnings_df[warnings_df["预警等级"] == "黄色"])

            p_warn = doc.add_paragraph()
            p_warn.add_run(
                f"全年级共发现{warn_count}条预警信息："
                f"红色预警{red_count}条，黄色预警{yellow_count}条。"
            ).font.size = Pt(11)

            # 按班级统计表格
            if "class" in warnings_df.columns:
                doc.add_heading("预警分布（按班级）", level=2)
                warn_by_class = warnings_df["class"].value_counts()
                warn_table = doc.add_table(rows=len(warn_by_class) + 1, cols=2)
                warn_table.style = "Table Grid"
                warn_table.alignment = WD_TABLE_ALIGNMENT.CENTER

                for i, h in enumerate(["班级", "预警数量"]):
                    cell = warn_table.rows[0].cells[i]
                    cell.text = h
                    for para in cell.paragraphs:
                        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        for run in para.runs:
                            run.font.bold = True
                            run.font.size = Pt(9)

                for row_idx, (cls_name, cnt) in enumerate(warn_by_class.items(), 1):
                    warn_table.rows[row_idx].cells[0].text = cls_name
                    warn_table.rows[row_idx].cells[1].text = str(cnt)
                    for ci in range(2):
                        for para in warn_table.rows[row_idx].cells[ci].paragraphs:
                            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                            for run in para.runs:
                                run.font.size = Pt(9)

            # 预警类型分布
            if "预警类型" in warnings_df.columns and warn_count > 0:
                doc.add_heading("预警类型分布", level=2)
                type_counts = warnings_df["预警类型"].value_counts()
                for t, c in type_counts.items():
                    p = doc.add_paragraph(f"  · {t}：{c}条")
                    for run in p.runs:
                        run.font.size = Pt(10)

            # 红色预警详情
            if red_count > 0:
                doc.add_heading("红色预警详情（紧急关注）", level=2)
                red_df = warnings_df[warnings_df["预警等级"] == "红色"]
                for _, row in red_df.iterrows():
                    p = doc.add_paragraph()
                    run = p.add_run(
                        f"● {row.get('student_name', '-')}"
                        f"（{row.get('class', '-')}）：{row.get('预警描述', '')}"
                    )
                    run.font.color.rgb = RGBColor(0xCC, 0x00, 0x00)
                    run.font.size = Pt(10)
    except Exception:
        doc.add_paragraph("（预警数据暂不可用）")

    # ===== 页脚 =====
    doc.add_paragraph()
    doc.add_paragraph()
    footer = doc.add_paragraph()
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer.add_run("本报告由「班级学情智能分析与预警系统」自动生成")
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0x99, 0x99, 0x99)

    ai_note = doc.add_paragraph()
    ai_note.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = ai_note.add_run("AI 分析内容由大模型生成，仅供参考")
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0x99, 0x99, 0x99)

    # ===== 保存 =====
    exports_dir = _ensure_exports_dir()
    grade_clean = grade_filter.replace("/", "_") if grade_filter else "全年级"
    filename = f'年级学情报告_{grade_clean}_{exam_name}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.docx'
    filepath = os.path.join(exports_dir, filename)
    doc.save(filepath)
    logger.info(f"年级报告已生成：{filepath}")
    return filepath

