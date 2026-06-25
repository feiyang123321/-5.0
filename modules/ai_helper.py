"""
AI辅助分析模块 - 班级学情分析系统 v5.0

所有远程 AI 调用统一委托给 ai_providers.call_ai_intelligent()，
不再直接 import openai。
保留所有模板分析函数作为离线回退。
"""

import json
import traceback

import pandas as pd

from utils.logger import get_logger
from modules import ai_providers

logger = get_logger()


# ==================== 班级整体分析 ====================

def generate_class_analysis(overview_df, exam_name):
    """
    生成班级整体分析。
    AI 失败时自动回退到本地模板。
    """
    prompt = _build_class_analysis_prompt(overview_df, exam_name)
    result = ai_providers.call_ai_with_timeout(
        prompt, temperature=0.7, timeout=30
    )

    if not result or not result.strip():
        logger.info("班级分析：AI 不可用，使用本地模板")
        return _template_class_analysis(overview_df, exam_name)

    logger.info("班级分析：使用 AI 生成")
    return result


def _build_class_analysis_prompt(overview_df, exam_name):
    """构造班级整体分析的 Prompt"""
    data_summary = f"考试名称：{exam_name}\n"
    cols = ["科目", "平均分", "最高分", "最低分", "优秀率(%)", "及格率(%)", "标准差"]
    available_cols = [c for c in cols if c in overview_df.columns]
    data_summary += overview_df[available_cols].to_string(index=False)

    prompt = f"""请根据以下班级成绩数据进行分析，从以下维度给出专业点评：

{data_summary}

请按以下结构输出分析报告（每段2-3句话）：

1. **整体表现**：班级总体成绩概况
2. **优势科目**：哪些科目表现较好，为什么
3. **薄弱科目**：哪些科目需要加强，具体问题在哪
4. **教学建议**：针对薄弱科目给出2-3条具体可操作的教学建议
5. **关注重点**：哪些学生群体需要重点关注（如不及格人数较多的科目）

注意：用数据说话，引用具体数字。"""
    return prompt


# ==================== 学生个性化建议 ====================

def generate_student_advice(student_name, scores_dict, warning_info, class_avg_dict):
    """
    为单个预警学生生成个性化建议。
    AI 失败时自动回退到本地模板。
    """
    prompt = _build_student_advice_prompt(
        student_name, scores_dict, warning_info, class_avg_dict
    )
    result = ai_providers.call_ai_with_timeout(
        prompt, temperature=0.7, timeout=30
    )

    if not result or not result.strip():
        logger.info(f"学生建议[{student_name}]：AI 不可用，使用本地模板")
        return _template_student_advice(
            student_name, scores_dict, warning_info, class_avg_dict
        )

    logger.info(f"学生建议[{student_name}]：使用 AI 生成")
    return result


def _build_student_advice_prompt(student_name, scores_dict, warning_info, class_avg_dict):
    """构造学生个性化建议的 Prompt"""
    scores_text = "\n".join([
        f"  {subj}: {score}分（班级均分{class_avg_dict.get(subj, '未知')}分）"
        for subj, score in scores_dict.items()
    ])
    warning_text = "\n".join([f"  - {w}" for w in warning_info]) if warning_info else "  无预警"

    prompt = f"""请为以下学生生成一份个性化的学习建议报告（用于家长沟通）：

学生姓名：{student_name}
各科成绩：
{scores_text}
预警信息：
{warning_text}

请按以下结构输出（每段1-2句话，语气温暖专业）：

1. **整体表现**：综合评价该学生当前学习状态
2. **优势科目**：表扬优势，鼓励继续保持
3. **薄弱环节**：指出需要改进的地方
4. **具体建议**：给出3条具体可操作的学习建议（如每天练习什么、怎么复习）
5. **家长配合**：建议家长如何配合学校教育

注意：语气要积极正面，先肯定再建议，避免严厉批评。"""
    return prompt


# ==================== 预警综合分析 ====================

def generate_warning_report(warning_df, overview_df, exam_name):
    """
    生成预警综合分析报告。
    AI 失败时自动回退到本地模板。
    """
    prompt = _build_warning_report_prompt(warning_df, exam_name)
    result = ai_providers.call_ai_with_timeout(
        prompt, temperature=0.7, timeout=30
    )

    if not result or not result.strip():
        logger.info("预警报告：AI 不可用，使用本地模板")
        return _template_warning_report(warning_df, exam_name)

    logger.info("预警报告：使用 AI 生成")
    return result


def _build_warning_report_prompt(warning_df, exam_name):
    """构造预警综合分析的 Prompt"""
    total = len(warning_df)
    red_count = len(warning_df[warning_df["预警等级"] == "红色"]) if total > 0 else 0
    yellow_count = len(warning_df[warning_df["预警等级"] == "黄色"]) if total > 0 else 0
    type_counts = warning_df["预警类型"].value_counts().to_dict() if total > 0 else {}

    red_students = []
    if total > 0:
        red_df = warning_df[warning_df["预警等级"] == "红色"]
        for _, row in red_df.iterrows():
            red_students.append(f"  {row['student_name']}：{row['预警描述']}")

    data_text = f"""考试：{exam_name}
预警总人数：{total}
  红色预警：{red_count}人
  黄色预警：{yellow_count}人
预警类型分布：{json.dumps(type_counts, ensure_ascii=False)}
红色预警学生详情：
{chr(10).join(red_students) if red_students else '  无'}"""

    prompt = f"""请根据以下预警数据生成一份班级预警分析报告：

{data_text}

请按以下结构输出（简洁专业，适合教师参考）：

1. **预警概况**：总结班级整体预警情况
2. **紧急关注**：红色预警学生需要立即采取什么措施
3. **普遍问题**：从黄色预警中发现的共性问题
4. **干预策略**：给出班级层面的3-4条干预建议
5. **跟踪计划**：建议如何跟踪预警学生的改善情况"""
    return prompt


# ==================== AI 问答 ====================

def answer_teacher_question(question, overview_df, ranking_df, warning_df, exam_name):
    """
    AI 问答：基于真实班级数据回答教师问题。
    AI 失败时回退到模板问答。
    """
    # v6.0: 模板模式下直接使用数据驱动的模板回答，不使用通用模板（通用模板忽略数据）
    if ai_providers.get_ai_mode() == "template":
        logger.info("教师问答：模板模式，直接使用数据驱动回答")
        return _template_answer_question(question, overview_df, warning_df, exam_name)

    data_ctx = _build_teacher_question_context(
        overview_df, ranking_df, warning_df, exam_name
    )
    prompt = f"""你是一位经验丰富的初中教学数据分析师。请基于以下真实班级成绩数据，回答教师的问题。

{data_ctx}

【教师问题】
{question}

请给出专业、具体、可操作的回答（200-400字），用数据支撑结论。"""

    result = ai_providers.call_ai_with_timeout(
        prompt, temperature=0.7, timeout=30
    )

    if not result or not result.strip():
        logger.info("教师问答：AI 不可用，使用本地模板")
        return _template_answer_question(question, overview_df, warning_df, exam_name)

    logger.info("教师问答：使用 AI 生成")
    return result


def answer_grade_question(question, grade_overview, per_class_summary, warning_df, exam_name):
    """
    AI 问答：基于年级数据回答教师问题。
    AI 失败时回退到模板问答。
    """
    # 构建年级数据上下文
    data_ctx = _build_grade_question_context(grade_overview, per_class_summary, exam_name)
    prompt = f"""你是一位经验丰富的年级教学管理者。请基于以下真实年级成绩数据，回答教师的问题。

{data_ctx}

【教师问题】
{question}

请给出专业、具体、可操作的回答（200-400字），用数据支撑结论，注意班级间的横向对比。"""

    # v6.0: 模板模式下直接使用数据驱动的模板回答
    if ai_providers.get_ai_mode() == "template":
        logger.info("年级问答：模板模式，直接使用数据驱动回答")
        return _template_grade_question(question, grade_overview, per_class_summary, exam_name)

    result = ai_providers.call_ai_with_timeout(
        prompt, temperature=0.7, timeout=30
    )

    if not result or not result.strip():
        logger.info("年级问答：AI 不可用，使用本地模板")
        return _template_grade_question(question, grade_overview, per_class_summary, exam_name)

    logger.info("年级问答：使用 AI 生成")
    return result


def _build_grade_question_context(grade_overview, per_class_summary, exam_name):
    """构造年级问答的数据上下文"""
    lines = [f"【{exam_name}成绩数据】\n"]

    if hasattr(grade_overview, 'empty') and not grade_overview.empty:
        total_rows = grade_overview[grade_overview["科目"] == "总分"]
        if not total_rows.empty:
            t = total_rows.iloc[0]
            lines.append(f"考生总数：{int(t['参考人数'])}人")
            lines.append(f"年级均分：{t['平均分']}分（满分{int(t['满分'])}分）")
            lines.append(f"年级及格率：{t['及格率(%)']}%，优秀率：{t['优秀率(%)']}%")
            lines.append(f"最高分：{int(t['最高分'])}分，最低分：{int(t['最低分'])}分\n")

        subj_rows = grade_overview[grade_overview["科目"] != "总分"]
        if not subj_rows.empty:
            lines.append("各科年级均分：")
            for _, r in subj_rows.iterrows():
                lines.append(f"  {r['科目']}：均分{r['平均分']}分，及格率{r['及格率(%)']}%")

    if per_class_summary:
        lines.append("\n各班对比：")
        for cs in per_class_summary:
            lines.append(f"  {cs['班级']}：{cs.get('人数', '?')}人，均分{cs.get('均分', '?')}分，"
                         f"及格率{cs.get('及格率', '?')}%，优秀率{cs.get('优秀率', '?')}%")

    return "\n".join(lines)


def _template_grade_question(question, grade_overview, per_class_summary, exam_name):
    """本地模板：基于真实数据回答年级级别问题"""
    lines = [f"**基于{exam_name}年级成绩数据的分析：**\n"]

    q = question.strip()

    # 提取实际数据
    grade_avg = "?"
    grade_pass_rate = "?"
    total_students = "?"
    best_class = "?"
    worst_class = "?"

    if hasattr(grade_overview, 'empty') and not grade_overview.empty:
        total_rows = grade_overview[grade_overview["科目"] == "总分"]
        if not total_rows.empty:
            t = total_rows.iloc[0]
            grade_avg = str(t["平均分"])
            grade_pass_rate = f'{t["及格率(%)"]}%'
            total_students = str(int(t["参考人数"]))

        subj_rows = grade_overview[grade_overview["科目"] != "总分"]
        if not subj_rows.empty:
            worst_subj = subj_rows.loc[subj_rows["及格率(%)"].idxmin()]
            best_subj = subj_rows.loc[subj_rows["优秀率(%)"].idxmax()]
            lines.append(f"📊 年级整体：{total_students}人参考，均分{grade_avg}分，及格率{grade_pass_rate}")
            lines.append(f"✅ 优势科目：{best_subj['科目']}（优秀率{best_subj['优秀率(%)']}%）")
            lines.append(f"❌ 薄弱科目：{worst_subj['科目']}（及格率仅{worst_subj['及格率(%)']}%）\n")

    if per_class_summary:
        # 找出最好和最差的班级
        best = max(per_class_summary, key=lambda x: float(x.get("均分", 0)))
        worst = min(per_class_summary, key=lambda x: float(x.get("均分", 0)))
        best_class = best["班级"]
        worst_class = worst["班级"]

        if any(kw in q for kw in ["对比", "横向", "各班", "哪个班"]):
            lines.append("### 🏫 各班横向对比")
            lines.append(f"共{len(per_class_summary)}个班级，均分最高：{best_class}（{best['均分']}分），最低：{worst_class}（{worst['均分']}分）")
            diff = round(float(best["均分"]) - float(worst["均分"]), 1) if best.get("均分") and worst.get("均分") else "?"
            lines.append(f"班级间分差：{diff}分\n")

            # 列出所有班级
            for cs in sorted(per_class_summary, key=lambda x: -float(x.get("均分", 0))):
                lines.append(f"  · {cs['班级']}：均分{cs['均分']}分，及格率{cs['及格率']}%")

        if any(kw in q for kw in ["薄弱", "问题", "改进", "提升", "加强"]):
            lines.append(f"\n### 📋 改进建议")
            lines.append(f"1. 重点关注{worst_class}，深入分析其薄弱科目，针对性制定帮扶计划")
            lines.append(f"2. 推广{best_class}的优秀教学经验，组织年级教研交流")
            lines.append(f"3. 对年级薄弱科目加强集体备课和专项训练")

    if any(kw in q for kw in ["整体", "总体", "概况"]):
        lines.append(f"### 📊 年级整体情况")
        lines.append(f"全年级{total_students}名学生参加{exam_name}考试，均分{grade_avg}分。")
        lines.append(f"建议从班级管理、学科教学两个维度持续优化年级教学质量。")

    return "\n".join(lines)


def _build_teacher_question_context(overview_df, ranking_df, warning_df, exam_name):
    """构造教师问答的数据上下文"""
    ctx = f"考试名称：{exam_name}\n\n"
    ctx += "【班级统计数据】\n"
    if not overview_df.empty:
        cols = ["科目", "平均分", "最高分", "最低分", "优秀率(%)", "及格率(%)", "不及格人数"]
        available = [c for c in cols if c in overview_df.columns]
        ctx += overview_df[available].to_string(index=False) + "\n\n"

    if ranking_df is not None and not ranking_df.empty:
        ctx += f"【学生总数】{len(ranking_df)}人\n"
        if "总分" in ranking_df.columns:
            total_scores = ranking_df["总分"]
            ctx += (f"总分：最高{int(total_scores.max())}分，"
                     f"最低{int(total_scores.min())}分，"
                     f"均分{total_scores.mean():.1f}分\n\n")

    if warning_df is not None and not warning_df.empty:
        ctx += f"【预警数据】共{len(warning_df)}条预警\n"
        if "预警类型" in warning_df.columns:
            type_counts = warning_df["预警类型"].value_counts().to_dict()
            for t, c in type_counts.items():
                ctx += f"  {t}：{c}人\n"

    return ctx


# ==================== 本地模板回退函数 ====================
# （以下函数与 v4.5 保持一致，仅做必要适配）

def _template_class_analysis(overview_df, exam_name):
    """模板版班级分析（AI 不可用时的回退方案）"""
    lines = [f"## {exam_name} 班级成绩分析报告（本地模板版）\n"]
    lines.append("### 1. 整体表现\n")

    total_row = overview_df[overview_df["科目"] == "总分"]
    if not total_row.empty:
        t = total_row.iloc[0]
        lines.append(
            f"本次考试全班参考{int(t['参考人数'])}人，"
            f"总分平均{t['平均分']}分（满分{int(t['满分'])}），"
            f"最高{int(t['最高分'])}分，最低{int(t['最低分'])}分。"
            f"及格率{t['及格率(%)']}%，优秀率{t['优秀率(%)']}%。\n"
        )

    subj_data = overview_df[overview_df["科目"] != "总分"].copy()
    if not subj_data.empty:
        best = subj_data.loc[subj_data["优秀率(%)"].idxmax()]
        worst = subj_data.loc[subj_data["及格率(%)"].idxmin()]
        lines.append("\n### 2. 优势科目\n")
        lines.append(
            f"{best['科目']}表现最好，平均分{best['平均分']}，"
            f"优秀率{best['优秀率(%)']}%，及格率{best['及格率(%)']}%。\n"
        )
        lines.append("\n### 3. 薄弱科目\n")
        lines.append(
            f"{worst['科目']}需要重点关注，及格率仅{worst['及格率(%)']}%，"
            f"有{int(worst['不及格人数'])}人不及格，平均分{worst['平均分']}。\n"
        )

    lines.append("\n### 4. 教学建议\n")
    lines.append("1. 针对薄弱科目开展专项辅导，重点帮扶不及格学生\n")
    lines.append("2. 利用课余时间组织分层练习，提高整体及格率\n")
    lines.append("3. 优秀科目继续保持，可适当增加拓展训练\n")

    return "\n".join(lines)


def _template_student_advice(student_name, scores_dict, warning_info, class_avg_dict):
    """模板版学生建议（AI 不可用时的回退方案）"""
    lines = [f"## {student_name} 个性化学情报告\n"]
    lines.append("### 整体表现\n")
    total = sum(scores_dict.values())
    lines.append(f"本次考试总分{total}分。\n")

    best_subj = max(scores_dict, key=scores_dict.get)
    worst_subj = min(scores_dict, key=scores_dict.get)

    lines.append(f"\n### 优势科目\n")
    best_avg = class_avg_dict.get(best_subj, "?")
    lines.append(
        f"{best_subj}得分{scores_dict[best_subj]}分"
        f"（班级均分{best_avg}），表现突出，请继续保持！\n"
    )

    lines.append(f"\n### 薄弱环节\n")
    worst_avg = class_avg_dict.get(worst_subj, "?")
    lines.append(
        f"{worst_subj}得分{scores_dict[worst_subj]}分"
        f"（班级均分{worst_avg}），需要加强。\n"
    )

    if warning_info:
        lines.append(f"\n### 预警信息\n")
        for w in warning_info:
            lines.append(f"- {w}\n")

    lines.append("\n### 学习建议\n")
    lines.append("1. 制定每日学习计划，合理安排各科复习时间\n")
    lines.append("2. 针对薄弱科目，每天额外练习基础题目30分钟\n")
    lines.append("3. 遇到不懂的问题及时向老师和同学请教\n")
    lines.append("\n### 家长配合\n")
    lines.append(
        "建议家长关注孩子的学习状态，创造良好的学习环境，"
        "每晚检查作业完成情况，多鼓励少批评。\n"
    )

    return "\n".join(lines)


def _template_warning_report(warning_df, exam_name):
    """模板版预警报告（AI 不可用时的回退方案）"""
    lines = [f"## {exam_name} 预警分析报告（本地模板版）\n"]

    total = len(warning_df)
    red = len(warning_df[warning_df["预警等级"] == "红色"]) if total > 0 else 0
    yellow = len(warning_df[warning_df["预警等级"] == "黄色"]) if total > 0 else 0
    green = len(warning_df[warning_df["预警等级"] == "绿色"]) if total > 0 else 0

    lines.append(f"### 预警概况\n")
    lines.append(
        f"本次分析共检出{total}条预警记录："
        f"红色{red}条、黄色{yellow}条、绿色{green}条。\n"
    )

    if red > 0:
        lines.append(f"\n### 紧急关注（红色预警 {red}人）\n")
        red_df = warning_df[warning_df["预警等级"] == "红色"]
        for _, row in red_df.iterrows():
            lines.append(f"- {row['student_name']}：{row['预警描述']}\n")
        lines.append(
            "\n**建议**：立即与红色预警学生及家长沟通，"
            "了解成绩下滑原因，制定个性化补救方案。\n"
        )

    if yellow > 0:
        lines.append(f"\n### 普遍问题（黄色预警 {yellow}条）\n")
        type_counts = warning_df[warning_df["预警等级"] == "黄色"][
            "预警类型"
        ].value_counts()
        for t, c in type_counts.items():
            lines.append(f"- {t}：{c}条\n")

    lines.append("\n### 干预策略\n")
    lines.append("1. 对滑坡学生进行一对一面谈，了解家庭和学习状况\n")
    lines.append("2. 对偏科学生制定科目提升计划，每周跟踪一次\n")
    lines.append("3. 组织课后辅导小组，重点帮扶薄弱科目\n")
    lines.append("4. 对优秀生设置挑战目标，防止停滞不前\n")

    lines.append("\n### 跟踪计划\n")
    lines.append("建议在下次考试后重新运行预警分析，对比改善情况。\n")

    return "\n".join(lines)


def _template_answer_question(question, overview_df, warning_df, exam_name):
    """
    本地模板：基于规则回答常见教师问题。
    根据问题关键词选择不同回答模板。
    """
    lines = [f"**基于{exam_name}成绩数据的分析回答：**\n"]

    subj_data = pd.DataFrame()
    total_row = pd.Series(dtype="object")
    if not overview_df.empty:
        subj_data = overview_df[overview_df["科目"] != "总分"].copy()
        total_rows = overview_df[overview_df["科目"] == "总分"]
        if not total_rows.empty:
            total_row = total_rows.iloc[0]

    q = question.strip()

    # 整体情况
    if any(kw in q for kw in ["整体", "最需要改进", "班级整体", "整体情况", "总体"]):
        lines.append("### 📊 班级整体情况分析\n")
        if not total_row.empty:
            lines.append(
                f"本次{exam_name}全班参考{int(total_row['参考人数'])}人，"
                f"总分平均{total_row['平均分']}分（满分{int(total_row['满分'])}），"
                f"最高{int(total_row['最高分'])}分，最低{int(total_row['最低分'])}分。\n"
                f"全班及格率{total_row['及格率(%)']}%，优秀率{total_row['优秀率(%)']}%。\n"
            )
        if not subj_data.empty:
            worst = subj_data.loc[subj_data["及格率(%)"].idxmin()]
            best = subj_data.loc[subj_data["优秀率(%)"].idxmax()]
            lines.append(
                f"**✅ 优势科目：** {best['科目']}"
                f"（优秀率{best['优秀率(%)']}%，均分{best['平均分']}分，"
                f"及格率{best['及格率(%)']}%）\n"
            )
            lines.append(
                f"**❌ 最需改进科目：** {worst['科目']}"
                f"（及格率仅{worst['及格率(%)']}%，"
                f"{int(worst['不及格人数'])}人不及格，均分{worst['平均分']}分）\n"
            )
            lines.append(
                f"**💡 改进建议：** 建议立即对{worst['科目']}不及格的"
                f"{int(worst['不及格人数'])}名学生进行分层辅导，"
                f"每周安排2次专项练习。\n"
            )

    # 重点关注学生
    elif any(kw in q for kw in ["重点关注", "哪些学生", "需要关注", "干预", "帮扶"]):
        if warning_df is not None and not warning_df.empty:
            red_df = warning_df[warning_df["预警等级"] == "红色"]
            yellow_df = warning_df[warning_df["预警等级"] == "黄色"]
            lines.append(f"**🚨 红色预警（需立即干预）：** {len(red_df)}人\n")
            if len(red_df) > 0:
                for _, r in red_df.iterrows():
                    lines.append(f"- {r['student_name']}：{r['预警描述']}\n")
                lines.append("")
            lines.append(f"**⚠️ 黄色预警（需关注）：** {len(yellow_df)}人\n")
            if len(yellow_df) > 0:
                lines.append(
                    f"主要预警类型："
                    f"{yellow_df['预警类型'].value_counts().to_dict()}\n\n"
                )
            lines.append(
                "**💡 干预建议：**\n"
                "1. 红色预警学生 → 一对一谈话，了解原因，制定补习计划\n"
                "2. 偏科学生 → 与相应科目教师合作制定提升方案\n"
                "3. 成绩滑坡学生 → 家庭沟通，排查外界干扰因素\n"
            )
        else:
            lines.append("暂未检出需要重点预警的学生。\n")
            if not subj_data.empty:
                worst = subj_data.loc[subj_data["及格率(%)"].idxmin()]
                lines.append(
                    f"建议特别关注{worst['科目']}不及格的"
                    f"{int(worst['不及格人数'])}名学生。\n"
                )

    # 偏科/学习计划
    elif any(kw in q for kw in ["偏科", "学习计划", "科学", "制定"]):
        lines.append("### 📋 偏科分析与学习计划建议\n")
        if not subj_data.empty:
            if "标准差" in subj_data.columns:
                worst_std = subj_data.loc[subj_data["标准差"].idxmax()]
                lines.append(
                    f"**差异最大的科目：** {worst_std['科目']}"
                    f"（标准差{worst_std['标准差']}，学生之间分化严重）\n"
                )
            worst = subj_data.loc[subj_data["及格率(%)"].idxmin()]
            lines.append(
                f"**最易偏科的科目：** {worst['科目']}"
                f"（优秀率{worst['优秀率(%)']}%，"
                f"及格率{worst['及格率(%)']}%，"
                f"两极分化{abs(worst['优秀率(%)'] - worst['及格率(%)']):.0f}个百分点）\n"
            )
            lines.append(
                "**💡 针对偏科学生的计划建议：**\n"
                "1. 摸底排查：统计每名学生的优势科和薄弱科，建立偏科档案\n"
                "2. 制定科目提升计划：薄弱科每周额外练习3次，每次30分钟\n"
                "3. 优势科保持不放松，利用优势科建立学习信心\n"
                "4. 建议与家长沟通，配合监督薄弱科的课后复习\n"
            )

    # 趋势分析
    elif any(kw in q for kw in ["上次", "趋势", "变化", "相比", "进步", "退步"]):
        lines.append("### 📈 成绩趋势分析\n")
        lines.append(f"当前考试为：**{exam_name}**\n")
        if warning_df is not None and not warning_df.empty:
            slide_count = len(
                warning_df[warning_df["预警类型"].str.contains("滑坡", na=False)]
            )
            if slide_count > 0:
                lines.append(
                    f"**成绩滑坡提示：** 有{slide_count}名学生相比上次成绩"
                    f"出现明显下滑，已触发预警。建议关注这些学生的学习状态变化。\n"
                )
        if not total_row.empty:
            lines.append(
                f"当前{exam_name}总分均分{total_row['平均分']}分。\n"
                "如需更详细的两考对比分析，请配置 AI 接口后使用完整智能分析。\n"
            )
        lines.append(
            "**💡 建议：** 如已导入两次及以上考试数据，"
            "请配置 API Key 获取详细的趋势对比分析。\n"
        )

    # 家长会
    elif any(kw in q for kw in ["家长会", "摘要", "简短", "家长", "汇报"]):
        lines.append("### 🏫 家长会班级成绩分析摘要\n")
        if not total_row.empty:
            t = total_row
            lines.append(
                f"尊敬的家长：\n\n"
                f"本次{exam_name}已顺利结束，现将班级成绩情况向您简要汇报：\n\n"
                f"**整体概况：** 全班共{int(t['参考人数'])}人参加考试，"
                f"总分均分{t['平均分']}分，整体表现"
                f"{'良好' if t['及格率(%)'] >= 80 else '有待提升'}。"
                f"及格率{t['及格率(%)']}%，优秀率{t['优秀率(%)']}%。\n\n"
            )
        if not subj_data.empty:
            best = subj_data.loc[subj_data["优秀率(%)"].idxmax()]
            worst = subj_data.loc[subj_data["及格率(%)"].idxmin()]
            lines.append(
                f"**科目表现：**\n"
                f"- 优势科目：{best['科目']}（均分{best['平均分']}分）\n"
                f"- 需加强科目：{worst['科目']}（均分{worst['平均分']}分，"
                f"{int(worst['不及格人数'])}人不及格）\n\n"
            )
        lines.append(
            "**给家长的建议：**\n"
            "1. 与孩子一起分析试卷，找出失分原因\n"
            "2. 关注薄弱科目，制定合理的学习计划\n"
            "3. 多鼓励、少批评，帮助孩子建立学习信心\n"
            "4. 有疑问欢迎随时与班主任或科任老师沟通\n"
        )

    # 默认
    else:
        lines.append("### 📊 基于数据的分析\n")
        if not total_row.empty:
            t = total_row
            lines.append(
                f"本次{exam_name}全班参考{int(t['参考人数'])}人，"
                f"总分均分{t['平均分']}分，及格率{t['及格率(%)']}%，"
                f"优秀率{t['优秀率(%)']}%。\n"
            )
        if not subj_data.empty:
            worst = subj_data.loc[subj_data["及格率(%)"].idxmin()]
            best = subj_data.loc[subj_data["优秀率(%)"].idxmax()]
            lines.append(
                f"**优势科目：** {best['科目']}"
                f"（均分{best['平均分']}，优秀率{best['优秀率(%)']}%）\n"
                f"**薄弱科目：** {worst['科目']}"
                f"（均分{worst['平均分']}，及格率{worst['及格率(%)']}%，"
                f"{int(worst['不及格人数'])}人不及格）\n"
            )
        if warning_df is not None and not warning_df.empty:
            red_count = len(warning_df[warning_df["预警等级"] == "红色"])
            if red_count > 0:
                lines.append(f"**预警提醒：** {red_count}名学生触发红色预警，建议及时干预。\n")

    lines.append(
        "\n---\n*💡 提示：配置 AI 接口后可获得更精准的个性化分析。*"
    )
    return "\n".join(lines)


# ==================== 年级整体分析（v6.0 新增） ====================

def generate_grade_analysis(grade_overview, per_class_summary, exam_name):
    """
    生成年级整体分析报告。
    AI 失败时自动回退到本地模板。
    """
    prompt = _build_grade_analysis_prompt(grade_overview, per_class_summary, exam_name)
    result = ai_providers.call_ai_with_timeout(
        prompt, temperature=0.7, timeout=30,
        system_prompt="你是一位经验丰富的初中年级教学管理者，擅长年级层面的教学质量分析。",
    )

    if not result or not result.strip():
        logger.info("年级分析：AI 不可用，使用本地模板")
        return _template_grade_analysis(grade_overview, per_class_summary, exam_name)

    logger.info("年级分析：使用 AI 生成")
    return result


def _build_grade_analysis_prompt(grade_overview, per_class_summary, exam_name):
    """构造年级整体分析的 Prompt"""
    lines = [f"考试名称：{exam_name}\n"]

    # 年级概况
    if hasattr(grade_overview, 'empty') and not grade_overview.empty:
        total_rows = grade_overview[grade_overview["科目"] == "总分"]
        if not total_rows.empty:
            t = total_rows.iloc[0]
            lines.append(f"【年级总体数据】")
            lines.append(f"考生总数：{int(t['参考人数'])}人")
            lines.append(f"年级均分：{t['平均分']}分（满分{int(t['满分'])}分）")
            lines.append(f"及格率：{t['及格率(%)']}%，优秀率：{t['优秀率(%)']}%")
            lines.append(f"最高分：{int(t['最高分'])}分，最低分：{int(t['最低分'])}分")
            lines.append(f"标准差：{t['标准差']}")

        subj_rows = grade_overview[grade_overview["科目"] != "总分"]
        if not subj_rows.empty:
            lines.append("\n【各科年级均分】")
            for _, r in subj_rows.iterrows():
                lines.append(
                    f"  {r['科目']}：均分{r['平均分']}分，"
                    f"及格率{r['及格率(%)']}%，优秀率{r['优秀率(%)']}%"
                )

    # 各班对比
    if per_class_summary:
        lines.append("\n【各班对比】")
        for cs in sorted(per_class_summary, key=lambda x: -float(x.get("均分", 0))):
            lines.append(
                f"  {cs['班级']}：{cs.get('人数', '?')}人，"
                f"均分{cs.get('均分', '?')}分，"
                f"及格率{cs.get('及格率', '?')}%，"
                f"优秀率{cs.get('优秀率', '?')}%"
            )

    data_text = "\n".join(lines)

    return f"""请根据以下年级成绩数据进行分析，作为年级教学管理者，从宏观层面进行专业点评：

{data_text}

请按以下结构输出分析报告（每段3-5句话，专业且可操作）：

1. **年级整体表现**：年级总体成绩水平概况，与预期目标的对比
2. **班级差异分析**：班级间的差异程度，哪些班级表现突出/落后，可能的原因分析
3. **学科强弱分析**：哪些学科是年级强项/弱项，各学科的教学质量差异
4. **年级管理建议**：针对年级薄弱环节给出3-4条年级层面的管理建议（如教研方向、资源配置、教师培训等）
5. **重点关注方向**：需要年级管理层重点关注的学生群体和教学问题

注意：用数据说话，引用具体数字。分析要站在年级管理者的高度，不要局限于单个班级。"""


def _template_grade_analysis(grade_overview, per_class_summary, exam_name):
    """模板版年级分析（AI 不可用时的回退方案）"""
    lines = [f"## {exam_name} 年级成绩分析报告（本地模板版）\n"]
    lines.append("### 1. 年级整体表现\n")

    if hasattr(grade_overview, 'empty') and not grade_overview.empty:
        total_rows = grade_overview[grade_overview["科目"] == "总分"]
        if not total_rows.empty:
            t = total_rows.iloc[0]
            lines.append(
                f"全年级{int(t['参考人数'])}名学生参加考试，"
                f"年级均分{t['平均分']}分（满分{int(t['满分'])}），"
                f"最高{int(t['最高分'])}分，最低{int(t['最低分'])}分。"
                f"年级及格率{t['及格率(%)']}%，优秀率{t['优秀率(%)']}%。\n"
            )

        subj_data = grade_overview[grade_overview["科目"] != "总分"].copy()
        if not subj_data.empty:
            best = subj_data.loc[subj_data["优秀率(%)"].idxmax()]
            worst = subj_data.loc[subj_data["及格率(%)"].idxmin()]

            lines.append("\n### 2. 班级差异分析\n")
            if per_class_summary:
                best_cls = max(per_class_summary, key=lambda x: float(x.get("均分", 0)))
                worst_cls = min(per_class_summary, key=lambda x: float(x.get("均分", 0)))
                diff = round(float(best_cls["均分"]) - float(worst_cls["均分"]), 1)
                lines.append(
                    f"全年级{len(per_class_summary)}个班级，班级间均分差距为{diff}分。"
                    f"表现最好的是{best_cls['班级']}（均分{best_cls['均分']}分），"
                    f"需要关注的是{worst_cls['班级']}（均分{worst_cls['均分']}分）。\n"
                )
                if diff > 20:
                    lines.append(f"⚠️ 班级间差距较大（>{20}分），建议分析差异原因。\n")

            lines.append("\n### 3. 学科强弱分析\n")
            lines.append(
                f"✅ 年级优势学科：{best['科目']}"
                f"（优秀率{best['优秀率(%)']}%，均分{best['平均分']}分）\n"
            )
            lines.append(
                f"❌ 年级薄弱学科：{worst['科目']}"
                f"（及格率仅{worst['及格率(%)']}%，"
                f"{int(worst['不及格人数'])}人不及格，均分{worst['平均分']}分）\n"
            )

    lines.append("\n### 4. 年级管理建议\n")
    lines.append("1. 组织年级教研组对薄弱学科进行专题研讨，优化教学策略\n")
    lines.append("2. 对落后班级进行针对性帮扶，安排骨干教师指导\n")
    lines.append("3. 建立年级分层辅导机制，对学困生和优生分类施策\n")
    lines.append("4. 定期开展年级统测，动态监测教学质量变化\n")

    lines.append("\n### 5. 重点关注方向\n")
    if per_class_summary:
        lines.append(
            f"重点关注班级间发展不均衡问题，缩小班级差距；"
            f"同时关注学困生群体的转化效果。\n"
        )

    return "\n".join(lines)
