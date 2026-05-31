#!/usr/bin/env python3
"""生成 TradeMirror 腾讯黑客松作品说明文档 (DOCX)"""

from docx import Document
from docx.shared import Pt, Inches, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
import os

doc = Document()

# ── 全局样式 ──
style = doc.styles['Normal']
style.font.name = '微软雅黑'
style.font.size = Pt(11)
style.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

for level in range(1, 4):
    hs = doc.styles[f'Heading {level}']
    hs.font.name = '微软雅黑'
    hs.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
    hs.font.color.rgb = RGBColor(0x1A, 0x56, 0xDB)

# ── 辅助函数 ──
def add_heading(text, level=1):
    return doc.add_heading(text, level=level)

def add_para(text, bold=False, italic=False, size=None, color=None, align=None):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = bold
    run.italic = italic
    if size:
        run.font.size = Pt(size)
    if color:
        run.font.color.rgb = RGBColor(*color)
    if align:
        p.alignment = align
    return p

def add_bullet(text, level=0):
    p = doc.add_paragraph(text, style='List Bullet')
    p.paragraph_format.left_indent = Cm(1.27 * (level + 1))
    return p

def add_table(headers, rows):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = 'Light Grid Accent 1'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    # 表头
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = h
        for p in cell.paragraphs:
            for r in p.runs:
                r.bold = True
    # 数据行
    for row_data in rows:
        row = table.add_row()
        for i, val in enumerate(row_data):
            row.cells[i].text = str(val)
    return table


# ═══════════════════════════════════════════════
# 封面
# ═══════════════════════════════════════════════
doc.add_paragraph()
doc.add_paragraph()
add_para('TradeMirror', bold=True, size=36, color=(0x1A, 0x56, 0xDB), align=WD_ALIGN_PARAGRAPH.CENTER)
add_para('AI 个人交易教练 Agent', bold=True, size=22, align=WD_ALIGN_PARAGRAPH.CENTER)
doc.add_paragraph()
add_para('腾讯云黑客松 · AI 智能体争霸赛 · Agent 赛道', size=14, align=WD_ALIGN_PARAGRAPH.CENTER)
add_para('作品说明文档', size=14, align=WD_ALIGN_PARAGRAPH.CENTER)
doc.add_paragraph()
doc.add_paragraph()
add_para('团队成员：Huangxizhe11 / Moriartycccc / THUBAN233', size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
add_para('版本：v1.0  |  2026 年 5 月', size=12, align=WD_ALIGN_PARAGRAPH.CENTER)

doc.add_page_break()


# ═══════════════════════════════════════════════
# 1. 项目概述
# ═══════════════════════════════════════════════
add_heading('1. 项目概述')

add_para('一句话定位', bold=True, size=13)
add_para('不是帮你赚钱的 AI，是帮你认识自己的 AI。', italic=True, size=12, color=(0xDB, 0x5B, 0x1A))

doc.add_paragraph(
    'TradeMirror 是一个基于 24 维交易人格画像的 AI 个人交易教练 Agent。'
    '它通过分析用户的交割单、聊天记录和问卷数据，构建完整的交易人格画像，'
    '并提供个性化复盘、市场风格匹配、27 位大师对标、行为回测和停手信号五大主动视图。'
)

add_para('核心价值', bold=True, size=13)
add_bullet('数据驱动：24 维画像从真实交易数据中"长出"，不是主观自评')
add_bullet('知行合一：交叉验证"说的"和"做的"，发现用户自己都没意识到的行为模式')
add_bullet('持续进化：每笔交易、每次对话都在更新画像，越用越懂你')
add_bullet('隐私优先：三级脱敏保护，用户掌控数据去向')

doc.add_page_break()


# ═══════════════════════════════════════════════
# 2. 解决的问题
# ═══════════════════════════════════════════════
add_heading('2. 解决的问题')

add_para('散户交易的核心困境', bold=True, size=13)

doc.add_paragraph(
    '大多数散户亏损的根本原因不是信息不足，而是不了解自己的交易行为模式。'
    '他们会反复犯同样的错误——追涨、不止损、频繁换股——但自己浑然不知。'
    '市面上的炒股工具都在帮用户"看市场"，却没有一个帮用户"看自己"。'
)

add_para('现有方案的不足', bold=True, size=13)

add_table(
    ['问题', '现有方案', 'TradeMirror 的解决'],
    [
        ['不了解自己的交易风格', '手动记录 Excel', '自动从交割单生成 24 维画像'],
        ['不知道自己的弱点在哪', '凭感觉复盘', '量化分析：追高 43 次，次日亏率 73%'],
        ['不知道跟高手差在哪', '看大师语录', '27 位大师数字人，场景级对标'],
        ['市场逆风时管不住手', '靠意志力', '画像+市场风格→自动停手信号'],
        ['复盘流于形式', '写日记', '数据驱动的个性化复盘报告'],
    ]
)

doc.add_page_break()


# ═══════════════════════════════════════════════
# 3. 核心功能
# ═══════════════════════════════════════════════
add_heading('3. 核心功能')

add_heading('3.1 24 维交易人格画像', level=2)
doc.add_paragraph(
    '从交割单、聊天记录和问卷三个数据源构建 24 维画像，涵盖：'
)
add_bullet('行为维度（14 维）：追涨频率、止损执行率、持仓周期、仓位集中度、换股率、回撤控制等')
add_bullet('心理维度（4 维）：信息依赖度、社交影响力、情绪脆弱度、知行合一度')
add_bullet('市场维度（6 维）：市场偏好、风格漂移、盈亏比、交易类型分布等')

add_heading('3.2 多模态数据融合', level=2)
doc.add_paragraph(
    '支持多种数据输入方式，零门槛接入：'
)
add_bullet('券商交割单 CSV/Excel 文件（自动识别 20+ 券商格式）')
add_bullet('QQ 邮箱自动扫描券商日结单邮件')
add_bullet('微信聊天记录 NLP 分析（知行偏差检测）')
add_bullet('智能问卷（169 题库，数据已覆盖的维度自动跳过）')

add_heading('3.3 五大主动视图', level=2)

add_table(
    ['视图', '功能', '示例输出'],
    [
        ['个性化复盘', '从你的数据出发，不是通用模板', '你追高 43 次，次日亏率 73%'],
        ['市场风格匹配', '每日判断 6 种市场风格', '今日退潮期，你的风格胜率仅 18%，建议休息'],
        ['27 位大师对标', '场景级对比，不是笼统评分', '你 vs 炒股养家：追涨频率高 3 倍，止损率低 40%'],
        ['行为回测热力图', '5 种市场下你的历史表现', '牛市你是高手，熊市你是韭菜'],
        ['停手信号', '画像+市场→主动预警', '连续 3 笔亏损，情绪波动上升，建议今日休息'],
    ]
)

add_heading('3.4 选股与策略引擎', level=2)
doc.add_paragraph(
    '不是推荐股票，而是帮你建立自己的交易体系：'
)
add_bullet('选股筛选：技术指标 + 基本面 + 大师风格三维筛选')
add_bullet('策略定制：模板改参 / 大师克隆 / 画像匹配三种模式')
add_bullet('回测验证：真实行情回测，输出收益、夏普比率、最大回撤、胜率')

add_heading('3.5 大师数字人系统', level=2)
doc.add_paragraph(
    '27 位大师（巴菲特、索罗斯、徐翔、炒股养家等）各自拥有独立的交易策略和数字人 Agent。'
    '每位大师基于真实价格数据进行模拟交易，账户跨天持久化，可随时查看持仓和业绩。'
    '用户可以"让巴菲特教我"，大师以自己的哲学实时指导。'
)

doc.add_page_break()


# ═══════════════════════════════════════════════
# 4. 技术架构
# ═══════════════════════════════════════════════
add_heading('4. 技术架构')

add_heading('4.1 五层架构', level=2)

add_table(
    ['层级', '职责', '核心模块'],
    [
        ['应用层', '意图路由 + 自动化推送', 'SKILL.md / report_gen / user_guide'],
        ['功能层', '业务逻辑引擎（8 个）', 'profile_engine / market_matcher / master_benchmark'],
        ['处理层', '数据加工管道', 'parse_broker / auto_sync / master_manager'],
        ['档案层', '人格描述（纯推导，不存新数据）', '24 维画像 / 大师档案 / 段位标签'],
        ['数据层', '一切数据之源（唯一真相源）', '交割单 / 市场价格 / 大师库 / 题库'],
    ]
)

doc.add_paragraph(
    '核心原则：数据层是唯一真相源。所有功能从数据层读，所有结果写回数据层。'
    '档案层是数据层的"描述视图"——不存新数据，只从数据层推导人格标签。'
)

add_heading('4.2 Agent 自主行为', level=2)

add_table(
    ['行为类型', '说明', '触发方式'],
    [
        ['自主感知', '用户拖入文件→自动识别类型→自动解析', '用户触发'],
        ['自主决策', '每日判断市场风格→对比画像→决定停手', '每日 08:30'],
        ['自主执行', '晨报/午间/收盘/复盘四档定时推送', 'WorkBuddy 定时任务'],
        ['主动推送', '画像报告生成后主动展示', '每次数据更新后'],
        ['主动预警', '异常行为（追涨/不止损）即时提醒', '实时监测'],
        ['持续进化', '每笔交易后自动更新 24 维画像', '每次对话后'],
    ]
)

add_heading('4.3 依赖的腾讯云服务', level=2)

add_table(
    ['服务', '用途', '自动化程度'],
    [
        ['QQ 邮箱', '扫描券商日结单邮件', '每日自动'],
        ['微云', '画像 + 报告加密备份', '每周自动'],
        ['腾讯文档', '报告同步，手机查看', '每次复盘后'],
        ['乐享知识库', '大师库 + 社区排行', '实时'],
        ['腾讯问卷', '自动创建交易人格测评', '首次引导'],
        ['CNB Git', '代码 + 题库备份', '每周自动'],
        ['multi-search-engine', '16 引擎全网搜新闻', '每日晨报'],
        ['WeStock Data', 'A 股实时行情、龙虎榜', '实时'],
    ]
)

doc.add_page_break()


# ═══════════════════════════════════════════════
# 5. 创新亮点
# ═══════════════════════════════════════════════
add_heading('5. 创新亮点')

add_heading('5.1 "镜子"范式——让 AI 帮你看自己', level=2)
doc.add_paragraph(
    '市面所有炒股 AI 都在做"看市场"的事：选股、荐股、预测。'
    'TradeMirror 反其道而行——不看市场，看用户自己。'
    '24 维画像 + 镜子人 Agent = 一面让你看清自己交易行为的镜子。'
)

add_heading('5.2 知行偏差检测', level=2)
doc.add_paragraph(
    '交叉验证用户"说的"和"做的"：用户说"我不追高"，但交割单显示追了 3 次涨停。'
    '这种偏差是散户亏损的核心原因，但从未被量化过。'
    'TradeMirror 通过聊天记录 NLP + 交割单分析，首次将知行偏差量化为可追踪的指标。'
)

add_heading('5.3 大师数字人——不是语录，是策略', level=2)
doc.add_paragraph(
    '不是给用户看巴菲特的名言，而是让巴菲特的交易策略在真实行情上跑模拟盘。'
    '每位大师是独立的 Strategy 类，拥有精确的买卖规则、仓位管理和止损逻辑。'
    '用户可以直观看到"如果我是巴菲特，这周会怎么操作"。'
)

add_heading('5.4 智能问卷——只问不知道的', level=2)
doc.add_paragraph(
    '169 题库储备，但不会全部问一遍。'
    '引擎先分析交割单已覆盖的维度，只对数据无法推导的心理维度出题。'
    '用户通常只需回答 5-10 题，3 分钟完成。'
)

add_heading('5.5 三级隐私保护', level=2)
doc.add_paragraph(
    '本地模式：数据不出电脑。'
    '云端模式：上传前自动脱敏（股票变匿名代号，金额模糊化）。'
    '社区模式：完全匿名后参与蒸馏，可选成为社区 AI 分身。'
    '用户随时可切换，raw 文件夹永不上传。'
)

doc.add_page_break()


# ═══════════════════════════════════════════════
# 6. 使用流程
# ═══════════════════════════════════════════════
add_heading('6. 使用流程')

add_heading('6.1 首次使用（三步引导）', level=2)

add_para('第一步：导入历史交易数据', bold=True)
doc.add_paragraph(
    '用户拖入券商交割单 CSV/Excel → Agent 自动解析 → 生成初始 24 维画像。'
    '支持华泰、东方财富、中信、国君等 20+ 券商格式。'
)

add_para('第二步：智能问卷补全', bold=True)
doc.add_paragraph(
    'Agent 分析画像缺口 → 自动生成 5-10 题问卷 → 创建腾讯问卷二维码。'
    '用户扫码或在对话中直接回答。'
)

add_para('第三步：配置自动同步', bold=True)
doc.add_paragraph(
    '引导用户设置券商 APP 邮件推送 → QQ 邮箱每日自动扫描 → 交割单自动导入。'
    '设置完成后，用户无需任何手动操作。'
)

add_heading('6.2 日常使用', level=2)

add_table(
    ['时间', 'Agent 行为', '用户操作'],
    [
        ['08:30', '每日晨报 + 停手信号判断', '看一条推送'],
        ['11:30', '午间市场快报', '看一条推送'],
        ['15:00', '收盘市场简报', '看一条推送'],
        ['18:00', '盘后复盘 + 大师圆桌会', '看报告，可选互动'],
        ['随时', '拖入文件/聊天/提问', 'Agent 自动响应'],
    ]
)

doc.add_page_break()


# ═══════════════════════════════════════════════
# 7. 项目数据
# ═══════════════════════════════════════════════
add_heading('7. 项目数据')

add_table(
    ['指标', '数据'],
    [
        ['代码文件数', '15+ Python 脚本'],
        ['画像维度', '24 维'],
        ['大师数量', '27 位（可扩展）'],
        ['题库容量', '169 题'],
        ['策略模板', '6 个预设'],
        ['支持券商', '20+ 家'],
        ['市场风格分类', '6 种'],
        ['自主行为类型', '6 种'],
        ['依赖腾讯云服务', '8 项'],
    ]
)

doc.add_page_break()


# ═══════════════════════════════════════════════
# 8. 快速开始
# ═══════════════════════════════════════════════
add_heading('8. 快速开始')

add_para('环境要求', bold=True, size=13)
add_bullet('Python 3.8+')
add_bullet('WorkBuddy 已安装')
add_bullet('pip install akshare pandas（行情数据，可选）')

add_para('安装步骤', bold=True, size=13)
doc.add_paragraph(
    '1. 将 trade-mirror 文件夹放入 ~/.workbuddy/skills/\n'
    '2. 运行 python3 run_pipeline.py --mode demo 验证\n'
    '3. 在 WorkBuddy 中说"帮我复盘"即可开始使用'
)

add_para('CLI 命令示例', bold=True, size=13)
doc.add_paragraph(
    '# 选股：按大师风格筛选\n'
    'python3 trade_mirror.py screen --master 巴菲特 --top 20\n\n'
    '# 策略：大师克隆\n'
    'python3 trade_mirror.py strategy clone 炒股养家\n\n'
    '# 回测：Demo 快速验证\n'
    'python3 trade_mirror.py backtest --demo --template turtle'
)

doc.add_page_break()


# ═══════════════════════════════════════════════
# 9. 未来规划
# ═══════════════════════════════════════════════
add_heading('9. 未来规划')

add_table(
    ['阶段', '目标', '说明'],
    [
        ['短期', '社区大师蒸馏', '用户行为→匿名化→社区大师画像→喂入数字人引擎'],
        ['中期', '多人协作复盘', '团队/圈子内匿名分享画像对比，互相激励'],
        ['长期', 'AI 交易教练平台', '从个人工具升级为 SaaS 平台，服务更多散户'],
    ]
)

doc.add_page_break()


# ═══════════════════════════════════════════════
# 10. 附录
# ═══════════════════════════════════════════════
add_heading('10. 附录')

add_heading('10.1 24 维画像维度列表', level=2)

add_table(
    ['类别', '维度', '数据来源'],
    [
        ['行为', '追涨频率 / 止损执行率 / 持仓周期 / 仓位集中度', '交割单'],
        ['行为', '换股率 / 回撤控制 / 盈亏比 / 交易频率', '交割单'],
        ['行为', '市场偏好 / 风格漂移 / 日内特征 / 交易类型', '交割单'],
        ['心理', '信息依赖度 / 社交影响力', '聊天记录 + 对话'],
        ['心理', '情绪脆弱度 / 知行合一度', '聊天记录 + 对话 + 交割单'],
        ['市场', '牛市表现 / 熊市表现 / 震荡市表现', '交割单 + 行情数据'],
    ]
)

add_heading('10.2 27 位大师列表', level=2)
doc.add_paragraph(
    '巴菲特、索罗斯、芒格、彼得·林奇、格雷厄姆、费雪、利弗莫尔、'
    '炒股养家、徐翔、赵老哥、asking、瑞鹤仙、乔帮主、龙飞虎、'
    '涅槃重生、作手新一、小鳄鱼、方新侠、佛山无影脚、欢乐海岸、'
    '章盟主、上海溧阳路、宁波桑田路、深圳金田路、机构专用、'
    '镜子人（用户 AI 分身）、自定义大师（社区蒸馏）'
)


# ── 保存 ──
output_path = os.path.join(os.path.dirname(__file__), 'TradeMirror_作品说明文档.docx')
doc.save(output_path)
print(f'文档已生成：{output_path}')
