"""素材库 · 三级导航：项目 → 素材 → 详情

项目页和素材页用同一种卡片样式（封面 + 名称 + 元信息），风格统一。
"""
import os, sys, re, json, sqlite3, subprocess, hashlib, time, atexit, traceback, threading, queue, shutil, collections
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

_EXE_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
if os.path.exists(os.path.join(_EXE_DIR, 'portable.txt')):
    # 便携模式：数据放程序目录下的 data 文件夹，可整包拷到别的机器/U 盘
    APP_DIR = os.path.join(_EXE_DIR, 'data')
else:
    APP_DIR = os.path.join(os.environ.get('APPDATA', os.path.expanduser('~')), 'MediaLibrary')
IS_PORTABLE = os.path.exists(os.path.join(_EXE_DIR, 'portable.txt'))
DB = os.path.join(APP_DIR, 'media.db')
TH = os.path.join(APP_DIR, 'thumbs')
STRIP = os.path.join(APP_DIR, 'strips')
LOG_PATH = os.path.join(APP_DIR, 'app.log')


def log(msg):
    """写 app.log。

    必须在主题系统之前定义：load_theme()/clean_rounded_cache() 在模块导入时就会调用，
    如果它们在 log 定义之前报错，程序会在启动阶段直接崩掉（v1.30.0 踩过）。
    """
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        with open(LOG_PATH, 'a', encoding='utf-8') as fh:
            fh.write(time.strftime('%Y-%m-%d %H:%M:%S') + ' ' + msg + chr(10))
    except Exception:
        pass

from PIL import Image, ImageTk

CHILDREN = set()
CREATE_NO_WINDOW = 0x08000000 if os.name == 'nt' else 0


VIDEO_EXT = ('.mp4', '.mov', '.m4v', '.avi', '.mkv')
IMAGE_EXT = ('.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff', '.heic')
RAW_EXT = ('.cr2', '.cr3', '.nef', '.arw', '.dng', '.raf', '.rw2', '.orf', '.srw')
MEDIA_EXT = VIDEO_EXT + IMAGE_EXT + RAW_EXT
CARD_W, CARD_H = 290, 163
THUMB_WORKERS = 4

VERSION = '1.39.1'
BUILD = time.strftime('%Y-%m-%d')
CHANGELOG = [
    ('v1.35.0', '2026-12-11', ['新增「剪辑清单」：一行一个镜头，拖/选素材进槽位，缩略图可放大',
                               '剪辑清单有简单/专业两种模式：专业模式多出镜号、状态、备注、多机位（A/B·相机·运镜）',
                               '剪辑清单可导出 CSV、按镜头顺序把素材复制成文件夹']),

    ('v1.33.0', '2026-12-10', ['F1 改成互动式引导：右边一直挂个小窗，列出 6 件事，不挡你操作',
                               '做完一步它自己打勾并跳到下一步：有素材、拷过卡、打过分、用过筛选、看过U盘、跑过体检或撤销',
                               '没插 U 盘、暂时用不上的步骤可以「跳过这步」，跳过的也记住',
                               '「分步图解」还是原来那 6 张卡片，「完整教程」是长文档']),
    ('v1.32.2', '2026-12-10', ['教程改成引导式：F1 打开的是分步引导，一步一张卡，能直接点「现在扫描 / 打开拷卡」去做',
                               '引导记住看到第几步，下次打开接着看；空库页也加了「新手引导」入口',
                               '原来那份长文档收进「完整教程」按钮，内容没删']),
    ('v1.32.1', '2026-12-10', ['双击预览画面直接进播放（详情页、逐条打标窗、悬浮大图都能双击）',
                               '多选模式下双击卡片进详情，不用先退多选',
                               '图片素材双击只提示「这是图片」，不会误进播放']),
    ('v1.32.0', '2026-12-07', ['素材卡信息行加「机型 · 色彩」，跟影视飓风素材库的卡片信息对齐',
                               '新增「机型」「色彩（Log）」两行筛选，值从库里自动汇总，没数据就不占地方',
                               '排序加「最近更新」，按文件拍摄/修改时间排',
                               '详情页显示色彩（Log），标签里带 D-Log / S-Log3 之类会自动认出来',
                               '修机型一直不显示的 bug（卡片读错了列，永远是空）']),
    ('v1.31.0', '2026-12-07', ['新增鼠标悬浮预览：卡片停 0.4 秒弹出大图，移开自动收起，4K 素材不卡界面',
                               '新增拖动排序：按住卡片拖到别的位置松手即可重排，自动切到「手动顺序」',
                               '排序菜单加「手动顺序」；手动排过之后新导入的素材排在末尾',
                               '拖动未超过 8 像素按点击处理，不会误把「打开预览」变成排序']),
    ('v1.30.1', '2026-12-06', ['修启动崩溃：缩略图缓存目录里有旧圆角图时，程序会在导入阶段报 NameError 打不开',
                               '修素材卡缩略图不显示（PIL 导入被误删，界面报 apply thumb err）']),
    ('v1.30.0', '2026-12-24', ['查重更安全：U盘/内存卡/网络盘没有回收站时不再删文件，只提示；回收部分失败不再谎报全部成功',
                               '撤销查重清理时明确提醒「文件还在回收站，请手动还原」',
                               '导入图片时的指纹计算移到后台线程，批量导图不再卡界面',
                               '机内评分覆盖现在能完整 Ctrl+Z（评分和相机三个字段一起回滚）',
                               '修 200% DPI 下圆角卡片内容偏移；查重长链不再误并成一组',
                               '批量重命名撤销记录落盘，重启后仍可撤销']),
    ('v1.29.0', '2026-12-22', ['新增「相似图查重」：感知哈希找连拍/重复，按阈值分组，每组选保留',
                               '勾选的图片移到 Windows 回收站（可还原），不吃硬盘不永久删',
                               '导入图片时顺便算好指纹，查重时不用重算']),
    ('v1.28.0', '2026-12-20', ['导入打标方式收敛成一个三态（逐条打标 / 整批标签 / 不打标），扫描/添加/拷卡/拖拽/粘贴五个入口共用',
                               '拷卡窗口删掉「跳过本次打标」勾选和那段长说明，改成三个单选按钮',
                               '整批标签模式在导入前会问一次套哪些标签；取消就整批不导']),
    ('v1.27.0', '2026-12-18', ['外观颜色加格式校验：手输错误的颜色会被拒绝，坏配置启动时自动回退默认（不再打不开）',
                               '「重新读取相机信息」改到后台线程（RAW 多的时候不再卡界面），覆盖评分可 Ctrl+Z',
                               '批量重命名：文件改名成功但库更新失败时会自动改回文件名',
                               '我的U盘：卡片右键可「拷这一条到本机」',
                               '空状态文案更新（已支持拖拽和 Ctrl+V）']),
    ('v1.26.1', '2026-12-17', ['浅色主题补全：工具栏/筛选条/顶栏/对话框都跟着主题走（原来只换了 7 个主色，会黑底黑字）',
                               '圆角卡片真正生效：卡片内容内缩，四角能看出圆角']),
    ('v1.26.0', '2026-12-16', ['新增「外观设置」：3 套预设主题（深色 / Mimo 浅色 / 午夜蓝）',
                               '颜色可自定义（背景/卡片/描边/文字/主色/顶栏），支持圆角卡片',
                               '卡片可关掉标签行，界面更干净']),
    ('v1.25.0', '2026-12-14', ['读取机内评分（尼康/佳能/索尼照片的 EXIF Rating）并覆盖库评分',
                               '读取 XMP 颜色标签与相机品牌型号，卡片和详情页都会显示型号',
                               '工具菜单新增「重新读取相机信息」，可对已有素材补读']),
    ('v1.24.0', '2026-12-12', ['新增「批量重命名」：模板 {项目}_{日期}_{序号} 等，先预览再执行，可撤销',
                               '「我的U盘」新增「拷这个项目到本机」：拷文件 + 照搬标签/评分入库',
                               '支持把文件/文件夹直接拖进窗口导入（失败时仍可用 Ctrl+V）']),
    ('v1.23.0', '2026-12-10', ['星级筛选补齐 1★/2★/3★/4★/5★ 精确筛选，保留「4★以上」',
                               '新增「集合」：把常用筛选组合存下来，一键切回',
                               '每天首次启动自动备份数据库（保留 7 份）',
                               '数据库开 WAL + 常用字段索引，上千条更跟手',
                               '支持 Ctrl+V 粘贴导入：在资源管理器复制文件/文件夹，回程序按 Ctrl+V 直接导入']),
    ('v1.22.0', '2026-12-08', ['「我的U盘」优先复用 U 盘库自带的缩略图缓存，不再每次从慢速 U 盘重抽 4K 帧',
                               '素材超过 120 张后，键盘翻页和「从详情返回」能正确定位（之前会丢焦点）',
                               '导入中途取消会提示「剩余 N 个没有导入」',
                               '后台导入的重复检查改成一次查询（100 个文件不再查 100 次）',
                               '网格里批量打星也能 Ctrl+Z 撤销',
                               '拷卡总结里的「备份成功」改成真实计数']),
    ('v1.21.1', '2026-12-07', ['拷卡：备份目录不可写会先说清楚；总结里分开报「备份成功/失败」，失败时提示别格式化 SD',
                               '扫描文件夹：有目录读取失败会列出来（原来静默跳过）',
                               '预制标签保存失败会回滚并提示（原来只改界面不落库）']),
    ('v1.21.0', '2026-12-07', ['素材页改成分页加载：先画 120 张，滚到底或点「加载更多」再接着画',
                               '拷卡导入（不弹逐条打标时）改到后台线程跑，几百个文件不再卡界面']),
    ('v1.20.0', '2026-12-06', ['界面回调出错不再只写日志：会弹一次错误提示（8 秒内不重复）',
                               '多选时点卡片只刷新那一张，不再整页重建（上百条时明显变快）',
                               '网格批量打星/套标签改成一次批量写入，失败自动回滚并提示',
                               '网格和 U 盘的缩略图改用固定 4 线程池，不再一次开几十个线程',
                               '播放循环 20ms→50ms，播放时不再占满主线程',
                               '清理失效、撤销都会明确报告「处理了几条 / 几条没恢复」']),
    ('v1.19.0', '2026-12-05', ['选中素材打星/套标签后，卡片立刻刷新（以前只写库、界面不变，看着像没生效）',
                               '拷卡导入 0 条时明确列出原因，不再静默（原来只显示「导入 0 条」）',
                               '缩略图统一按 700 宽生成，切换页面不再重复抽帧（更快）',
                               '我的U盘窗口：双击卡片可看大图']),
    ('v1.18.0', '2026-12-04', ['清理失效：盘符被别的盘占用时不再误删记录；删除前自动备份库，且可 Ctrl+Z 撤销',
                               '转移素材：只删除「库已改成功」的源文件，失败的不删',
                               '转移时复制 media.db 会先备份目标已有的库，不再直接覆盖',
                               '修复路径/扫描导入统一用绝对路径，避免同一文件出现两条记录',
                               '窗口位置保存加 0.8 秒防抖，拖动窗口不再狂写数据库']),
    ('v1.17.5', '2026-12-03', ['记住窗口位置；启动时若窗口落在屏幕外会自动居中',
                               '主窗口被异常隐藏时 4 秒内自动拉回（主动最小化不影响）',
                               '工具菜单新增「把窗口拉回屏幕中央」']),
    ('v1.17.4', '2026-12-03', ['修复：「我的U盘」窗口鼠标滚轮无效（事件被主窗口全局滚动吃掉）',
                               '滚轮现在递归绑到每张卡片上，并用 break 阻止冒泡']),
    ('v1.17.3', '2026-12-03', ['打标窗口支持键盘：1–5 打分、0 清除、空格播放/暂停、P 精选、X 废片',
                               '焦点在输入框时不抢键（在那里按数字就是打字）']),
    ('v1.17.2', '2026-12-03', ['补齐：批量打标（逐条预览）窗口也支持打星和声音',
                               '两处播放都做了关窗兜底，不会留下后台解码进程']),
    ('v1.17.1', '2026-12-03', ['U 盘检测改到后台线程，慢盘不再让界面每 8 秒卡一下',
                               '项目改名为已有项目时会先确认，不再静默合并',
                               '转移/修复时如果备份失败，会明确报错并中止（不再静默继续）']),
    ('v1.17.0', '2026-12-03', ['修复（重要）：导入时打的星会丢失——打标窗口在入库前弹出，评分写不进去',
                               '修复：运镜标签不再被互斥误删（「推+摇」是合理的组合）',
                               '选片网格超过 300 条会提示还有多少未显示',
                               '导入汇总把「已存在/无效」的文件也算进跳过数',
                               '清空标签会清掉「上次标签」记忆；停止播放即释放音频句柄']),
    ('v1.16.1', '2026-12-03', ['修复：往已有项目里拷新卡时，项目里以前的素材会被重新拉进打标流程',
                               '拷卡的后台线程不再直接读界面变量（Tk 变量只能在主线程读写）']),
    ('v1.16.0', '2026-12-03', ['打标窗口可以打星（1–5 星，再点一次取消）',
                               '打标窗口的播放带声音（可关），长片只放前 5 分钟',
                               '记住上次用过的标签，每次拷卡不用重新全选']),
    ('v1.15.1', '2026-12-03', ['批量套标签改为同组互斥：新「近景」自动顶掉「远景」，「废片」顶掉「可用」',
                               '打标预览提速：缩略图 1960→1400px、片带 6→4 帧']),
    ('v1.15.0', '2026-12-03', ['导入打标窗口新增「▶ 播放」：边看边打标，不用再开详情页',
                               '「跳过这个」改名为「不导入这个」（它本来就不入库，之前的名字误导）',
                               '导入结束会汇总「入库 N 条 / 跳过 M 条」']),
    ('v1.14.0', '2026-12-02', ['素材卡片在项目内不再重复显示项目名，改为「分组 · 分辨率」',
                               '项目数量少于一行时居中排列，不再留下大块空白']),
    ('v1.13.2', '2026-12-02', ['修复：素材库转移 / 修复路径后不更新卷序列号，导致刚搬好的文件被标「盘符已换」',
                              '选片网格：1–5 打分、0 清除、P 精选、X 废片、空格放大预览 全部可用',
                              '导入后的「未打标」判定改为按实际插入的 id，不再依赖系统时钟',
                              '尺寸未知的图片（如 HEIC）显示「—」而不是 0.0MP']),
    ('v1.13.1', '2026-12-02', ['选片网格：未选中的卡片不再显示蓝色空方块',
                               '修复网格卡片尺寸与缩略图被 DPI 缩放两次的问题']),
    ('v1.13.0', '2026-12-02', ['新增「选片网格」：缩略图多选，批量打分/套标签/标废片',
                               '支持 全选 / 反选 / 只选未打标 / 取消选择',
                               '导入后若有未打标素材，会问「是否进入选片网格」']),
    ('v1.12.0', '2026-12-02', ['支持图片：扫描/添加/拷卡会把 JPG/PNG/HEIC 与 RAW 一起导入',
                               '图片卡片显示「图片」角标和分辨率（MP），RAW 显示「RAW」并借同名 JPG 做缩略图',
                               '素材页新增「类型：全部 / 视频 / 图片」筛选',
                               '图片和 RAW 走整批入库，不逐条弹窗；视频仍然逐条预览打标']),
    ('v1.11.1', '2026-12-02', ['标签检索：保留输入框提示文字（不再一打开就清空）',
                               '回车直接按第一个匹配标签筛选']),
    ('v1.11.0', '2026-12-02', ['新增「标签检索」：自定义标签也能搜、能按用量排序、能一键筛',
                               '标签条会显示当前生效的自定义筛选并可点击取消',
                               '可切换「全库统计」跨项目看标签用量']),
    ('v1.10.1', '2026-12-02', ['修复：「我的U盘」卡片尺寸被 DPI 缩放两次，缩略图过大、标签和星级被挤出卡片']),
    ('v1.10.0', '2026-12-02', ['桌面版新增「我的U盘」：自动发现 U 盘里的便携库并询问是否加入索引',
                               '索引窗口只读展示 U 盘库的项目/缩略图/标签/评分，可复制目录、打开文件夹',
                               '便携版不显示该入口，只管理自己 data 里的库（与桌面版隔离）']),
    ('v1.9.0', '2026-12-02', ['修复（高危）：撤销移除时撞上同路径的新记录会把它覆盖掉，现在改为跳过并提示',
                              '缓存 key 加文件头哈希，同名同大小的副本不再串图/串声',
                              '长片播放越过音频窗口时自动预取下一段，不再中途静音',
                              '音频缓存加 LRU（默认上限 512 MB），超了自动删最旧',
                              '停止播放即关闭音频句柄，不再占用 WAV',
                              '全库搜索时标签条按当前结果集生成',
                              '改备注/重命名也算项目活动；扫描确认框「以后不再提示」不再取消导入']),
    ('v1.8.2', '2026-12-01', ['预览声音去掉 15 分钟上限：长片按 5 分钟窗口抽取，任意时长都能出声',
                              '音频改单声道 22.05 kHz，体积降到 1/4（5 分钟约 25 MB）',
                              '抽取时侧栏提示「正在抽取音轨…」']),
    ('v1.8.1', '2026-12-01', ['详情页预览支持声音：首次抽音轨到 data\\audio，之后走缓存',
                              '侧栏「🔇 静音 / 🔊 有声音」开关（会记住），拖时间轴自动对齐',
                              '工具菜单新增「清理音频缓存」']),
    ('v1.8.0', '2026-12-01', ['缩略图/时间轴缓存 key 改为「文件名+大小+时间」，搬库或换盘后不再重抽',
                              '移除记录可 Ctrl+Z 撤销（存整行快照，连标签评分一起插回）',
                              '搜索支持「本项 / 全库」切换',
                              '扫描导入前先列出推断的项目/分组，可统一改后再入库',
                              '时间轴首次生成显示「已等 N 秒」，不再像卡死']),
    ('v1.7.3', '2026-12-01', ['项目页新增「进行中 / 往期 / 全部」视图，右键可归档/恢复',
                              '项目卡片显示最近活动（今天 / 昨天 / N 天前），并按活动时间排序',
                              '打标、评分、改状态都会刷新活动时间']),
    ('v1.7.2', '2026-12-01', ['修复：详情页时间轴一打开就报错（fmt_time 改了参数名忘改函数体）',
                              '导入/拷卡完成后直接进刚写入的项目，不再回去自己找',
                              '详情页加上一条/下一条（按钮 + PageUp/PageDown）',
                              '有记录缺卷序列号且文件都在时，工具栏提示「卷序列号未记录 N 条」，点一下补记',
                              '工具菜单新增「导出素材清单（CSV）」']),
    ('v1.7.1', '2026-12-01', ['卷序列号缓存改为「转移/体检前强制重读」，避免刚换盘时用旧号判断',
                              '体检窗口与 CSV 补上「卷不符」；状态条文案统一（关自动体检也能正确显示）',
                              '转移：全部被卷不符跳过时给出正确原因；信息栏不再把缺失/跳过算进可搬体积',
                              '补记卷序列号前自动备份数据库']),
    ('v1.7.0', '2026-12-01', ['新增卷序列号：盘符被别的盘占用时卡片标「盘符已换」，不再当成正常文件',
                              '体检统计「卷不符」并计入状态条；素材库转移跳过这些文件',
                              '工具菜单新增「补记卷序列号」，给老记录补上']),
    ('v1.6.1', '2026-12-01', ['素材库转移：复制过程实时进度（含当前文件名），不再像卡死',
                              '转移前预检目标盘剩余空间，不够直接拦下',
                              '改为「先备份改库、后删源文件」，中途崩了也不会出现文件没了库还指旧路径',
                              '校验统一用 verify_copy：以源文件实际大小为准，库记录 size=0 也照样校验']),
    ('v1.6.0', '2026-12-01', ['改回：选了「本批标签」也照样逐条弹窗，标签只作为每条默认值',
                              '「跳过本次打标」仍是整批静默入库']),
    ('v1.5.2', '2026-12-01', ['拷卡窗口新增「导入方式」提示：动手前就写明会逐条弹窗、整批套用本批标签，还是不打标']),
    ('v1.5.1', '2026-12-01', ['工具栏「导入弹窗」按钮直接显示开/关状态，避免导入静默后找不到原因',
                              '拷卡窗口会提示「逐条打标开关当前是关」；导入完成后说明这次为什么没弹窗']),
    ('v1.5.0', '2026-12-01', ['新增「素材库转移」：选目标文件夹 → 复制素材并校验大小 → 自动改库路径（改库前备份）',
                              '可同时把缩略图缓存与 media.db 复制到 <目标>\\data，方便搬到 U 盘/新机器',
                              '默认保留源文件；勾选「校验通过后删除源文件」才会删']),
    ('v1.4.5', '2026-12-01', ['修复路径可手动选源盘：D: → E: 这种「旧盘还在、只是搬家」也能整盘改写',
                              '源盘按钮上直接显示条数与失效数']),
    ('v1.4.4', '2026-11-30', ['修复：「打开所在文件夹」经常定位不到文件（explorer /select 参数写法不对）',
                              '缺盘 / 文件已删时给出明确提示，不再静默无反应',
                              '超长路径自动用 \\\\?\\ 前缀重试']),
    ('v1.4.3', '2026-11-30', ['磁盘读取扫描加进度条：显示「已读 / 总数 · 百分比」，完成后显示耗时']),
    ('v1.4.2', '2026-11-30', ['磁盘体检到期改为启动弹窗（可「立即体检 / 明天再说 / 本周期不再提醒」）',
                              '状态条提醒保留，弹窗关掉后仍在']),
    ('v1.4.1', '2026-11-30', ['新增：磁盘体检周期可配（7/14/30/60/90 天或手动）',
                              '新增：到期没检查会在工具栏挂「磁盘体检超期 N 天」提醒，点开即体检',
                              '新增：周期设成超过 60 天时，界面立刻警告「坏块可能来不及发现」']),
    ('v1.4.0', '2026-11-30', ['新增：空状态引导（库空 / 筛选无结果时给按钮）',
                              '新增：从详情返回保持滚动位置，且不再清掉筛选',
                              '新增：搜索框占位提示 + 一键清空（Esc 也可）',
                              '新增：素材页快捷键提示条',
                              '新增：Ctrl+Z 撤销评分 / 状态 / 批量打标',
                              '新增：排序（评分 / 添加时间 / 时长 / 大小 / 名称）',
                              '新增：磁盘健康窗口（SMART + 库内文件读取扫描）',
                              '工具栏收纳：体检/修复路径/标签设置/清理失效进「工具 ▾」']),
    ('v1.3.6', '2026-11-30', ['修复（高危）：清理失效不再删除「未连接盘」的记录，标签/评分/备注保得住',
                              '修复：修复路径在尺寸和时长都未知时判「无法校验」，不再放行',
                              '修复：搜索和标签筛选转义 % 与 _，输入 % 不再匹配全部',
                              '切换项目时清空缩略图队列；体检跳过尺寸未知的记录']),
    ('v1.3.5', '2026-11-30', ['修复路径加二次校验：尺寸一致才自动改写（库里没尺寸记录时用时长兜底），'
                              '同名不同片会被标为尺寸/时长不符并跳过']),
    ('v1.3.4', '2026-11-30', ['更新日志日期改为固定值（原来全部引用 BUILD，重打包会把历史日期改成当天）',
                              'app.log 每行加上日期，跨天排查不再混淆']),
    ('v1.3.3', '2026-11-30', ['拷卡界面项目名旁新增「选择已有…」，可直接从库里已有项目里挑，也能继续手输新名字']),
    ('v1.3.2', '2026-11-30', ['逐条预览打标窗口新增「▶ 预览播放」：边看片段边打标，与详情页同一套流式解码']),
    ('v1.3.1', '2026-11-30', ['素材页「批量打标」改为逐条预览：大图 + 时间轴 + 标签一起走，'
                       '支持「剩余全部沿用」「跳过这个」，与拷卡后的预览打标一致']),
    ('v1.3.0', '2026-11-30', ['拷卡新增「本批标签」：选一次标签，复制完一次性打给整批文件，不再逐条弹窗']),
    ('v1.2.9', '2026-11-30', ['新增批量打标入口：素材页标题栏按钮 + 卡片右键，'
                       '范围可选「选中的 / 当前筛选结果 / 整个项目」，支持追加或覆盖']),
    ('v1.2.8', '2026-11-30', ['修复：时间轴用数据库里的旧时长抽帧会超出片尾，导致一直显示「生成中」；'
                       '改用实际探测时长，失败时显示「时间轴不可用」']),
    ('v1.2.7', '2026-11-30', ['修复：把 macOS 在 SD 卡上生成的 ._xxx 附属文件（4096 字节）当成视频导入，'
                       '表现为「无预览 / 0 秒」；现在扫描、添加、拷卡、入库四处都过滤']),
    ('v1.2.6', '2026-11-30', ['修复：打标弹窗在拷卡窗口持有 grab 时被 Tk 置为 withdrawn（看不见但会挡住操作）']),
    ('v1.2.5', '2026-11-30', ['修复：拷卡导入时的打标弹窗被拷卡窗口压住']),
    ('v1.2.4', '2026-11-30', ['拷卡导入完成不再弹模态提示（会被拷卡窗口挡住，像卡死）；结果直接显示在拷卡窗口里']),
    ('v1.2.3', '2026-11-30', ['修复：导入预览弹窗在子线程里操作 Tk，导致预览卡在「载入预览…」或显示「无法预览」']),
    ('v1.2.2', '2026-11-30', ['预览播放改回按真实时间推进：宁可丢帧也保持实时']),
    ('v1.2.1', '2026-11-30', ['预览播放改为按已显示帧推进进度，4K 降到 8 fps 保证实时；停止时确保进程退出']),
    ('v1.2.0', '2026-11-30', ['详情页新增预览播放：后台流式解码（4K 实测 5–8 fps），空格暂停',
                       '使用教程补充「跳过本次打标」与播放说明']),
    ('v1.1.8', '2026-11-30', ['拷卡窗口新增「跳过本次打标」勾选，导入时不再逐条弹窗',
                       '打标弹窗新增「跳过本次打标」按钮：当前及剩余文件不打标直接入库']),
    ('v1.1.7', '2026-11-30', ['修复：在对话框里滚动教程/日志时，背后的列表也跟着滚']),
    ('v1.1.6', '2026-11-30', ['内置使用教程：关于页「使用教程」按钮 + F1 快捷键',
                       '随包附带 使用教程.md，可打印或转发']),
    ('v1.1.5', '2026-11-30', ['素材页新增评分筛选：全部 / 已评分 / 4★以上 / 5★ / 未评分',
                       '打分后若正开着评分筛选，列表会立即刷新']),
    ('v1.1.4', '2026-11-30', ['提高次要文字对比度：体检报告、日志、提示文字不再发灰',
                       '报告与日志正文改用微软雅黑，中文不再回退成细字体']),
    ('v1.1.3', '2026-11-30', ['界面改为 DPI 感知渲染 + 按系统缩放放大布局：高分屏不再发糊',
                       '缩略图/预览帧按实际像素取图，放大后依然清晰']),
    ('v1.1.2', '2026-11-30', ['缩略图改为 4 线程并发 + 硬解，并按视口优先（57 张从 90 秒降到约 18 秒）',
                       '详情页首图改为异步载入，去掉进页面时 1.6–2.9 秒的卡死']),
    ('v1.1.1', '2026-11-30', ['启动后台静默体检，工具栏常驻「库健康」状态条，点开即完整体检',
                       '体检窗口新增「启动时自动体检」开关']),
    ('v1.1.0', '2026-11-30', ['缺盘提示：卡片显示「E: 缺盘」，封面灰化，不再假装「无预览」',
                       '修复失效路径：按盘符改写 / 按文件名搜索，写入前自动备份 media.db',
                       '素材体检：缺文件 · 疑似重复 · 仅一份副本 · 无缩略图，可导出 CSV',
                       '键盘打分：1–5 评分、0 清除、P 精选、X 废片、方向键移动、回车打开',
                       '版本号与更新日志']),
    ('v1.0.0', '2026-11-29', ['详情页可拖动时间轴预览',
                              '取帧改用 d3d11va 硬解，约 0.66 s/帧']),
    ('v0.9', '2026-11-28', ['三级导航 · 标签体系 · 拷卡双备份 · 便携模式']),
]

HELP_TEXT = r'''
# 台风素材库 · 使用教程

## 一、这是什么
本地视频素材管理器：扫描 → 缩略图 → 按项目/分组归类 → 打标签和评分 → 筛选检索 → 拷卡备份。
全程离线，不联网、不要账号。

## 二、数据放在哪
- 桌面版（含安装版）：%APPDATA%\MediaLibrary\ 里的 media.db、thumbs、strips
- 便携版（U 盘）：程序目录下的 data\ 里
- 两个版本共用同一套库文件格式，但**数据不互通**：换位置要复制整个 data 或 MediaLibrary 目录

## 三、导入素材
1) 扫描文件夹：选中一个目录，按「第一层文件夹 = 项目、第二层 = 分组」自动归类。
2) 添加文件：手工挑几个视频，按所在文件夹名当项目名。
3) 拷卡：选 SD 卡目录 → 复制到素材根目录（桌面版 D:\素材，便携版 <exe>\素材），可同时备份一份到电脑。
   「项目名」右侧「选择已有…」可从库里现有项目里挑，也可以直接手输新名字；
   「本批标签」= 先选好一组标签，它会作为**每条素材的默认标签**带进逐条预览弹窗（照样逐条弹，每条都能改）；
   「跳过本次打标」= 这批完全不打标，直接入库。
- 导入弹窗开着时，每个文件会先给你看大图 + 6 帧时间轴，顺手打标签；关掉后批量静默导入。

## 四、标签体系
- 预制 5 组：色彩 / 景别 / 运镜 / 机位 / 状态（可在「标签设置」里增删改、排序）
- 单条：右键卡片 → 加/去标签，或「编辑标签 / 备注」
- 批量（逐条预览）：素材页标题栏「批量打标」或右键卡片，逐条显示大图 + 6 帧时间轴，
  可改项目/分组/标签/备注；左上角「▶ 预览播放」可边看边打标；按钮：保存并继续 / 剩余全部套用（覆盖）/ 跳过这个 / 关闭
  范围取「已选中的」，没选中就是「当前筛选结果」
- 批量（快速）：右键 →「整批加同一标签」，一次给一批套同一组标签，不逐条看
- 老入口：先点「多选」选中若干条 → 「批量改标签」（还能顺带改备注/项目/分组）
- 自定义标签：编辑窗口里「自定义」一栏，逗号分隔

## 五、找素材（三秒定位）
素材页顶部有三行筛选，可叠加使用：
1. 分辨率：4K / 2.7K / 1080P / 全部
2. 评分：全部 / 已评分 / 4★以上 / 5★ / 未评分
3. 标签：只显示当前项目里实际存在的标签，每组之间是「且」的关系
再配合右上角搜索框（搜文件名、标签、备注），例如「D-Log + 航拍 + 全景」三步点完。

## 六、打分与快捷状态（键盘）
- 1 ~ 5：给当前卡片打分；0：清除评分
- P：标记「精选」；X：标记「废片」；再按一次取消
- ↑ ↓ ← →：在卡片间移动（蓝色描边）；Enter：打开详情；Esc：返回
- 打分后如果正开着评分筛选，列表会立即刷新

## 七、详情页（播放与拖动）
- 「▶ 预览播放」：后台流式解码播放（4K 实测 5–8 fps，1080P 更快）；空格暂停/继续；无声音
- 时间轴（胶片条 + 进度条）整块可点、可拖，大图区实时换帧
- ← / →：精确 ±1 帧；Shift + ← / →：跳 5 秒；Home / End：首尾帧
- 看过的帧进内存缓存，回拖不用等
- 需要带声音的完整播放，点右侧「播放」交给系统播放器

## 八、缺盘与修复路径（重要）
- 卡片显示「E: 缺盘」= 记录还在，只是那个盘没插；标签、评分、备注都保得住，插上盘自动恢复
- 修复路径：工具栏「修复路径」→ 按盘分组 → 选目标盘（或文件夹）→ **先点「预览（不写入）」** →
  确认数量后「开始修复」。改写前会自动备份数据库到 data\backup\media-时间.db
- **整盘搬家（如 D: → E:）**：先「源盘」里点选 D:，目标指向 E:；旧盘还在也没关系
- 只有「存在且字节尺寸一致」才自动改写（库里没尺寸记录时用时长兜底；两者都没有则标「无法校验」）；
  同名但尺寸/时长对不上的会标出来并跳过，避免把标签打到别的片子上
- 「清理失效」只删「文件确实被删」的记录（不删磁盘文件）；**缺盘（盘没插）的记录一律保留**，插上盘自动恢复

## 九、素材体检
工具栏「体检」，只读扫描，不删不改：
- 缺文件：分成「盘未连接」和「文件不存在」两类
- 疑似重复：同尺寸 + 同帧率 + 时长差 ≤ 0.5 秒
- 仅一份副本：本库里找不到同尺寸同时长的第二份（缺盘的记录不参与比对）
- 无缩略图：进过详情页会自动补
- 启动时会后台静默体检，结果在右上角状态条（灰=扫描中 / 绿=正常 / 琥珀=有问题），点一下打开体检
- 可在体检窗口关掉「启动时自动体检」

## 十、便携版 vs 安装版
- 便携版：整个文件夹放 U 盘，数据随盘走（程序目录下有 portable.txt 就进入便携模式）
- 安装版：装到 %LOCALAPPDATA%\Programs\台风素材库，有桌面/开始菜单快捷方式，卸载项在「应用和功能」
- 卸载默认不删素材库数据，勾了才会清 %APPDATA%\MediaLibrary

## 素材库转移（换盘 / 换机器）

`工具 ▾ → 素材库转移（搬到新盘）…`

1. 选目标文件夹（例如 `E:\素材`）
2. 勾要不要一起复制缩略图缓存（省得重新抽帧）、要不要连 `media.db` 一起放到 `<目标>\data`
3. 点「开始转移」：逐文件复制 → **校验字节数** → 全部完成后备份数据库并改写路径

- 开始前会**预检目标盘剩余空间**，不够就拦下；复制过程中有进度条和当前文件名
- 顺序是「复制 → 校验 → 备份并改库 → 最后删源」，中途中断不会出现文件没了、库还指旧路径
- 默认 **保留源文件**；勾了「删除源文件」才会在改库成功后删
- 只处理「当前素材根目录下」的记录，别的盘的记录不动（那些用「修复路径」处理）
- 搬完先抽查几个文件，确认无误再手动删旧目录

## 预览声音

详情页侧栏点 **🔇 预览静音 / 🔊 预览有声音**（默认静音，开关会记住）：

- 首次开声会花 0.3~2 秒把音轨抽成 WAV（存 `data\audio\`，之后走缓存）
- 拖时间轴会重新对齐声音；停止播放就静音
- 长片按 **5 分钟窗口**抽取（按时间对齐），任意时长都能出声；单个缓存约 26 MB
- 缓存占空间：`工具 ▾ → 清理音频缓存`

## 标签检索（含自定义标签）

标签条只显示预设分组里的标签，自定义标签以前搜不到。现在素材页标题栏有 **「标签检索」**：

- 列出当前项目（或勾「全库统计」）所有标签，按用量排序，标明所属分组或 `[自定义]`
- 输入框边打边筛；**回车/双击/点「按这个标签筛选」** 就按它过滤
- 筛上之后标签条会出现蓝色的 `自定义 标签名 ✕`，点一下取消

## 我的U盘（桌面版当总控）

便携版放在 U 盘里，桌面版可以当总控：

- 插上 U 盘后，桌面版每 8 秒扫一次盘，发现 `<盘符>\台风素材库U盘版\portable.txt` 就会**问你一次**
  要不要加入索引（同一块盘同一时间点只问一次）
- 主界面工具栏点 **「我的U盘」**：列出 U 盘库的项目、素材缩略图、标签、评分
- 底部可以 **复制目录** / **打开文件夹** / 刷新
- **全程只读**：只打开对方的 media.db 读数据，不会写它

**便携版没有这个入口**：便携版只看自己 `data\media.db` 里的库，看不到本机桌面版的素材——
两个库是各自独立的，要合并请用「素材库转移」或「修复路径」。

## 全库搜索

素材页右上角「搜索：本项 / 全库」切换：

- **本项**（默认）：只在当前项目里搜
- **全库**：跨项目搜，卡片上仍显示各条所属项目

## 扫描导入前确认

`扫描文件夹` 现在会先弹一个确认框：列出前 40 个文件推断出的「项目 / 分组」，
可以填「统一项目」整体覆盖，确认后才入库。嫌烦可点「以后不再提示」。

## 进行中 / 往期

项目页顶部可切「进行中 / 往期 / 全部」：

- 项目按**最近活动**排序（最后一次添加或打标的时间），卡片上标「今天 / 昨天 / N 天前」
- 做完的项目右键 → **标记为「往期」**，就收进往期视图，不再占进行中的位置
- 往期项目右键 → **恢复为「进行中」**
- 切到「进行中」但一个都没有时，会提示你往期里还有几个

## 导入之后去哪了

导入/拷卡完成后会**直接进刚写入的那个项目**，不用再回项目页找。

## 导出素材清单

`工具 ▾ → 导出素材清单（CSV）`：在素材页里导出当前项目，在项目页导出全库。
字段：项目 / 文件名 / 分组 / 标签 / 评分 / 时长 / 分辨率 / 帧率 / 大小 / 路径 / 添加时间。

## 盘符被别的盘占用（卷序列号）

- 导入时会记下文件所在**卷的序列号**；光看盘符分不出「同一张卡」还是「换了张卡」
- E: 换了一张卡时，库里那些 E: 记录会显示红色角标 **盘符已换**，体检里有「卷不符」一项，转移会跳过它们
- 换读卡器/卡套**不会**变号（序列号写在卡的文件系统里）；但**重新格式化会生成新序列号**，
  这时标「盘符已换」是正常的——内容确实已经不是原来那批了
- 老记录没有卷序列号：`工具 ▾ → 补记卷序列号`，按「此刻插着的那张盘」补
  （确认插的是原盘再用；补之前会自动备份库）

## 磁盘健康

`工具 ▾ → 磁盘健康 / 读取扫描`

- 列出物理磁盘：型号、介质、容量、健康状态、盘符（来自 Windows 的 `Get-PhysicalDisk`）
- 有管理员权限时还能读到温度、通电时间、读写错误计数、磨损
- **读取扫描**：把库里已有的文件逐个读头/中/尾各 1MB，报告读不出来或异常慢的文件；
  底部有进度条（已读 / 总数 · 百分比），完成后显示总耗时
- **体检周期**：7 / 14 / 30 / 60 / 90 天或手动
- 到期后：启动时**弹窗**提醒（立即体检 / 明天再说 / 本周期不再提醒），同时工具栏挂「磁盘体检超期 N 天」
- 周期设成超过 60 天会当场警告——坏块往往在两次检查之间就扩散了
- 扫描完自动记下时间；不想扫也可以点「标记今天已检查」
- U 盘和存储卡一般**不提供 SMART**，所以别指望看到温度/磨损；真正的坏道表面扫描需要管理员权限且可能几小时（`chkdsk X: /r`）

## 快捷键
| 场景 | 按键 | 作用 |
|---|---|---|
| 素材页 | 1~5 / 0 | 打分 / 清除 |
| 素材页 | P / X | 精选 / 废片（再按取消） |
| 素材页 | ↑↓←→ | 移动焦点 |
| 素材页 | Enter | 打开详情 |
| 素材页 / 详情 | Esc | 返回上一级 |
| 详情页 | 空格 | 预览播放 / 暂停 |
| 详情页 | PageUp / PageDown | 上一条 / 下一条（侧栏也有按钮） |
| 详情页 | ← → | 逐帧 |
| 详情页 | Shift + ← → | 跳 5 秒 |
| 详情页 | Home / End | 首帧 / 末帧 |
| 任意 | F1 | 打开新手引导（内含完整教程） |
| 任意 | Ctrl+Z | 撤销上一步评分 / 状态 / 批量打标 |

## 十二、常见问题
- 卡片一直「载入中…」：首次进项目要现抽缩略图（4K 约 1 秒一张，4 个并发），之后就快了
- 导进来的素材显示「无预览 / 0 秒」：多半是 macOS 在卡上生成的 ._xxx 附属文件（每个 4 KB）。
  v1.2.7 起扫描/添加/拷卡/入库都会自动跳过；旧记录已清理
- 预览播放有点卡：4K HEVC 顺序解码约 20 fps 是这台机器的上限，所以 4K 按 8 fps 出帧，宁可丢帧也保持实时；
  1080P 素材会顺很多。要完整流畅播放请用系统播放器
- 界面发糊：确认是 v1.1.3 以后版本；程序已按系统缩放渲染，若仍糊可设环境变量 MEDIA_SCALE=2 强制
- 拖时间轴很慢：4K HEVC 单帧解码约 0.7 秒是硬件上限，1080P 素材会快很多
- 数据怎么备份：整个 %APPDATA%\MediaLibrary 复制走即可；修复路径前程序也会自动备份库文件
'''

_DRIVES = {'ts': 0.0, 'set': set()}


def existing_drives(force=False):
    """当前存在的盘符集合（缓存 3 秒，避免每次渲染都扫盘）。"""
    now = time.time()
    if force or now - _DRIVES['ts'] > 3:
        got = set()
        for i in range(ord('C'), ord('Z') + 1):
            letter = chr(i)
            try:
                if os.path.exists(letter + ':\\'):
                    got.add(letter + ':')
            except Exception:
                pass
        _DRIVES['set'] = got
        _DRIVES['ts'] = now
    return _DRIVES['set']


USB_DIR_NAMES = ('台风素材库U盘版', '台风素材库', '台风素材库_便携版')


def find_usb_libs():
    """扫描各盘，找「便携版」素材库（有 portable.txt + data/media.db）。

    只读打开对方库，取条数/项目数/最近活动，不写、不改。
    """
    out = []
    for d in sorted(existing_drives(force=True)):
        for name in USB_DIR_NAMES:
            root = os.path.join(d + os.sep, name)
            if not os.path.isdir(root):
                continue
            if not os.path.exists(os.path.join(root, 'portable.txt')):
                continue
            db = os.path.join(root, 'data', 'media.db')
            if not os.path.exists(db):
                continue
            if os.path.abspath(root).lower() == os.path.abspath(_EXE_DIR).lower():
                continue                     # 自己就是便携版，跳过
            info = {'root': root, 'db': db, 'drive': d, 'name': name,
                    'items': 0, 'projects': 0, 'last': 0.0}
            try:
                con = sqlite3.connect('file:%s?mode=ro' % db.replace('\\', '/'), uri=True,
                                      timeout=3)
                info['items'] = con.execute('SELECT COUNT(*) FROM items').fetchone()[0]
                info['projects'] = con.execute(
                    "SELECT COUNT(DISTINCT COALESCE(project,'未分类')) FROM items").fetchone()[0]
                try:
                    info['last'] = con.execute(
                        'SELECT MAX(COALESCE(touched, added, 0)) FROM items').fetchone()[0] or 0.0
                except Exception:
                    try:        # 老库没有 touched 列
                        info['last'] = con.execute(
                            'SELECT MAX(COALESCE(added, 0)) FROM items').fetchone()[0] or 0.0
                    except Exception:
                        info['last'] = os.path.getmtime(db)
                con.close()
            except Exception as e:
                log('usb read err %s: %s' % (db, e))
            out.append(info)
    return out


class UsbLib:
    """只读取另一个库（U 盘里的便携库）。"""

    def __init__(self, root):
        self.root = root
        self.db = os.path.join(root, 'data', 'media.db')
        self.thumbs = os.path.join(root, 'data', 'thumbs')

    def _con(self):
        return sqlite3.connect('file:%s?mode=ro' % self.db.replace('\\', '/'), uri=True,
                               timeout=3)

    def projects(self):
        con = self._con()
        try:
            rows = con.execute(
                "SELECT COALESCE(project,'未分类') p, COUNT(*) c, SUM(COALESCE(dur,0)) d,"
                " MAX(COALESCE(added,0)) a FROM items GROUP BY p ORDER BY a DESC").fetchall()
            return rows
        except Exception as e:
            log('usb projects err %s' % e)
            return []
        finally:
            con.close()

    def items(self, project, limit=60):
        con = self._con()
        try:
            rows = con.execute(
                "SELECT id, path, name, tags, COALESCE(rating,0), COALESCE(dur,0)"
                " FROM items WHERE COALESCE(project,'未分类')=? ORDER BY name LIMIT ?",
                (project, limit)).fetchall()
            return rows
        except Exception as e:
            log('usb items err %s' % e)
            return []
        finally:
            con.close()

    def thumb_hit(self, path):
        """U 盘库里已经有这张图的缩略图就直接用，别从慢速 U 盘重抽 4K 帧。"""
        try:
            for wid in (z(700), z(520), z(210)):
                cand = os.path.join(self.thumbs, thumb_key(path, wid) + '.jpg')
                if os.path.exists(cand) and os.path.getsize(cand) > 500:
                    return cand
        except Exception as e:
            log('usb thumb_hit err %s' % e)
        return None

    def count(self, project):
        con = self._con()
        try:
            return con.execute("SELECT COUNT(*) FROM items WHERE COALESCE(project,'未分类')=?",
                               (project,)).fetchone()[0]
        except Exception:
            return 0
        finally:
            con.close()

    def cover(self, project):
        con = self._con()
        try:
            r = con.execute("SELECT path FROM items WHERE COALESCE(project,'未分类')=?"
                            " ORDER BY COALESCE(rating,0) DESC, name LIMIT 1", (project,)).fetchone()
            return r[0] if r else ''
        except Exception:
            return ''
        finally:
            con.close()


def kind_of(path):
    """'video' / 'image' / 'raw' / ''（靠扩展名判断）。"""
    e = os.path.splitext(str(path or ''))[1].lower()
    if e in VIDEO_EXT:
        return 'video'
    if e in IMAGE_EXT:
        return 'image'
    if e in RAW_EXT:
        return 'raw'
    return ''


def paired_jpg(path):
    """RAW 找同名 JPG（同目录、同主名、不同扩展名）。"""
    base = os.path.splitext(path)[0]
    for e in ('.jpg', '.JPG', '.jpeg', '.JPEG'):
        p = base + e
        if os.path.exists(p):
            return p
    return ''


def virtual_screen():
    """整个虚拟桌面的 (x, y, w, h)；多显示器、副屏拔掉都能算对。"""
    try:
        import ctypes
        u = ctypes.windll.user32
        x = u.GetSystemMetrics(76)      # SM_XVIRTUALSCREEN
        y = u.GetSystemMetrics(77)
        w = u.GetSystemMetrics(78)
        h = u.GetSystemMetrics(79)
        if w > 0 and h > 0:
            return x, y, w, h
    except Exception:
        pass
    return 0, 0, 0, 0


def drive_of(path):
    p = str(path or '')
    return p[:2].upper() if len(p) > 1 and p[1] == ':' else ''


_VOL_CACHE = {}


def volume_serial(path, force=False):
    """所在卷的序列号（十六进制，如 'A1B2C3D4'）；取不到返回 ''。

    盘符 E: 昨天是这张卡、今天换了另一张时，文件「存在」但内容不是原来那批，
    光看盘符分不出来，卷序列号可以。
    """
    d = drive_of(path)
    if not d:
        return ''
    now = time.time()
    hit = None if force else _VOL_CACHE.get(d)
    if hit and now - hit[1] < 5:
        return hit[0]
    serial = ''
    try:
        import ctypes
        from ctypes import wintypes
        volname = ctypes.create_unicode_buffer(261)
        fsname = ctypes.create_unicode_buffer(261)
        sn = wintypes.DWORD()
        maxlen = wintypes.DWORD()
        flags = wintypes.DWORD()
        ok = ctypes.windll.kernel32.GetVolumeInformationW(
            d + '\\', volname, 261, ctypes.byref(sn), ctypes.byref(maxlen),
            ctypes.byref(flags), fsname, 261)
        if ok:
            serial = '%08X' % sn.value
    except Exception as e:
        log('volume_serial err %s' % e)
    _VOL_CACHE[d] = (serial, now)
    return serial


def vol_state(path, stored):
    """'ok' 同一个卷 / 'mismatch' 盘符被别的盘占用 / 'unknown' 没记录或读不到。"""
    cur = volume_serial(path)
    if not cur or not stored:
        return 'unknown'
    return 'ok' if str(cur).upper() == str(stored).upper() else 'mismatch'


def is_offline(path):
    """文件所在盘不存在（不是文件被删，而是盘没插）。"""
    d = drive_of(path)
    return bool(d) and d not in existing_drives()

# 色彩（Log 曲线）单独提出来做筛选维度：它是「技术参数」，跟创作标签不是一回事
COLOR_TAGS = ('D-Log', 'D-Log M', 'S-Log3', 'S-Log2', 'N-Log', 'HLG', 'Rec.709', '普通')


def color_of(tags):
    """从标签里挑出色彩（Log 曲线）：一趟扫完，第一个命中的就是它。"""
    try:
        for t in (tags or '').replace('，', ',').split(','):
            t = t.strip()
            if t in COLOR_TAGS:
                return t
    except Exception:
        pass
    return ''

DEFAULT_TAG_GROUPS = [
    ('色彩', ['D-Log', 'D-Log M', 'S-Log3', 'HLG', '普通']),
    ('景别', ['远景', '全景', '中景', '近景', '特写']),
    ('运镜', ['固定', '推', '拉', '摇', '移', '跟', '升降', '环绕']),
    ('机位', ['航拍', '手持', '三脚架', '滑轨']),
    ('状态', ['可用', '精选', '废片', '待剪']),
]

THEME_PATH = os.path.join(APP_DIR, 'theme.json')

THEME_PRESETS = {
    'dark': {'name': '深色（默认）', 'preset': 'dark', 'bg': '#0d1117', 'panel': '#12171d', 'line': '#21262d',
             'fg': '#e6edf3', 'dim': '#a2adb8', 'accent': '#1f6feb', 'head': '#161b22',
             'btn': '#21262d', 'btn_fg': '#c9d1d9', 'badge': '#1f242c',
             'radius': 0, 'scale': 1.0, 'show_tags': 1},
    'mimo': {'name': 'Mimo 浅色', 'preset': 'mimo', 'bg': '#f5f6f8', 'panel': '#ffffff', 'line': '#e3e6ea',
             'fg': '#1c1f23', 'dim': '#6b7480', 'accent': '#2f6bff', 'head': '#ffffff',
             'btn': '#eef1f6', 'btn_fg': '#242a31', 'badge': '#e6ebf3',
             'radius': 14, 'scale': 1.0, 'show_tags': 1},
    'midnight': {'name': '午夜蓝', 'preset': 'midnight', 'bg': '#0b1220', 'panel': '#131c2e', 'line': '#22304a',
                 'fg': '#e8eefc', 'dim': '#93a3bd', 'accent': '#4c8dff', 'head': '#0f1728',
                 'btn': '#1b2740', 'btn_fg': '#cfe0ff', 'badge': '#1a2438',
                 'radius': 10, 'scale': 1.0, 'show_tags': 1},
}
THEME = dict(THEME_PRESETS['dark'])
THEME.setdefault('preset', 'dark')
TAG_FG = '#7ee787'          # 卡片标签文字色（浅色主题要压深，否则白底看不清）
# 面板内控件用的派生色（以前是硬编码，浅色主题下必须跟着变）
BTN = '#21262d'
BTN_FG = '#c9d1d9'
BADGE = '#1f242c'
CARD_RADIUS = 0
CARD_SCALE = 1.0
SHOW_TAGS = 1
BG = PANEL = LINE = FG = DIM = ACCENT = HEAD = ''


def clean_rounded_cache():
    """清掉旧的圆角卡片图（换主题/颜色后 key 变了，旧图不会再被用到）。"""
    try:
        if not os.path.isdir(TH):
            return 0
        n = 0
        for f in os.listdir(TH):
            # 早期版本存的是 rc_*.jpg，后来改成 png；两种都清，免得目录里一直堆旧图
            if f.startswith('rc_') and f.lower().endswith(('.png', '.jpg')):
                try:
                    os.remove(os.path.join(TH, f))
                    n += 1
                except Exception:
                    pass
        if n:
            log('cleaned %d rounded card cache files' % n)
        return n
    except Exception as e:
        log('clean rounded cache err %s' % e)
        return 0


def apply_theme(t=None):
    """把主题字典刷到全局颜色/开关上（必须在创建窗口前调用才彻底生效）。"""
    global THEME, BG, PANEL, LINE, FG, DIM, ACCENT, HEAD, CARD_RADIUS, CARD_SCALE, SHOW_TAGS
    global BTN, BTN_FG, BADGE, TAG_FG
    if t:
        THEME.update(t)
    BG = THEME['bg']
    PANEL = THEME['panel']
    LINE = THEME['line']
    FG = THEME['fg']
    DIM = THEME['dim']
    ACCENT = THEME['accent']
    HEAD = THEME['head']
    CARD_RADIUS = int(THEME.get('radius') or 0)
    BTN = THEME.get('btn') or '#21262d'
    BTN_FG = THEME.get('btn_fg') or '#c9d1d9'
    BADGE = THEME.get('badge') or '#1f242c'
    TAG_FG = THEME.get('tag') or ('#0f7b2f' if THEME.get('preset') in ('mimo', 'light') else '#7ee787')
    # 任何非法色值都退回深色默认，否则 Tk 创建控件时抛 TclError，程序直接起不来
    # 回退用「当前预设」的默认值，而不是一律深色——否则会出现深底白卡的混合外观
    _dflt = THEME_PRESETS.get(THEME.get('preset') or 'dark', THEME_PRESETS['dark'])
    for _k, _cur in (('bg', BG), ('panel', PANEL), ('line', LINE), ('fg', FG), ('dim', DIM),
                     ('accent', ACCENT), ('head', HEAD), ('btn', BTN), ('btn_fg', BTN_FG),
                     ('badge', BADGE)):
        if not valid_color(_cur):
            log('theme: invalid color for %s (%r), fallback' % (_k, _cur))
            _fallback = _dflt.get(_k)
            if _k == 'bg':
                BG = _fallback
            elif _k == 'panel':
                PANEL = _fallback
            elif _k == 'line':
                LINE = _fallback
            elif _k == 'fg':
                FG = _fallback
            elif _k == 'dim':
                DIM = _fallback
            elif _k == 'accent':
                ACCENT = _fallback
            elif _k == 'head':
                HEAD = _fallback
            elif _k == 'btn':
                BTN = _fallback
            elif _k == 'btn_fg':
                BTN_FG = _fallback
            elif _k == 'badge':
                BADGE = _fallback
    CARD_SCALE = float(THEME.get('scale') or 1.0)
    SHOW_TAGS = int(THEME.get('show_tags') or 1)


_COLOR_RE = re.compile(r'^#[0-9a-fA-F]{6}$')


def valid_color(c):
    return bool(isinstance(c, str) and _COLOR_RE.match(c.strip()))


def load_theme():
    try:
        if os.path.exists(THEME_PATH):
            with open(THEME_PATH, encoding='utf-8') as fh:
                t = json.load(fh)
            base = THEME_PRESETS.get(t.get('preset') or '', {})
            merged = dict(base) if base else dict(THEME_PRESETS['dark'])
            merged.update({k: v for k, v in t.items() if k in (
                'bg', 'panel', 'line', 'fg', 'dim', 'accent', 'head', 'radius', 'scale',
                'show_tags', 'preset')})
            return merged
    except Exception as e:
        log('load theme err %s' % e)
    d = dict(THEME_PRESETS['dark'])
    d.setdefault('preset', 'dark')
    return d


def save_theme(t):
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        with open(THEME_PATH, 'w', encoding='utf-8') as fh:
            json.dump(t, fh, ensure_ascii=False, indent=1)
        log('theme saved: %s' % t.get('preset'))
        return True
    except Exception as e:
        log('save theme err %s' % e)
        return False


try:
    apply_theme(load_theme())
except Exception as _e:      # 主题坏掉也要能启动
    apply_theme()
    log('startup theme fallback: %s' % _e)
try:
    clean_rounded_cache()
except Exception as _e:
    log('startup clean cache err %s' % _e)

# ---------- DPI 缩放 ----------
# exe 以前不是 DPI 感知的：Windows 把 1380x880 的画面位图整体放大 2 倍，界面就发糊。
# 现在启动时声明 DPI 感知，并按系统缩放比 S 放大所有像素尺寸；字号是磅值，Tk 会自动放大。
DPI = {'s': 1.0}


def S():
    return DPI['s']


def z(v):
    """设计像素 → 实际像素。"""
    try:
        return int(round(float(v) * DPI['s']))
    except Exception:
        return int(v)


def cbexc(ex):
    """不打扰用户的异常记录：写日志 + 控制台，不弹窗（交互路径另有 showerror）。"""
    try:
        log('CBEXC %r' % (ex,))
    except Exception:
        pass
    try:
        import traceback
        traceback.print_exception(type(ex), ex, ex.__traceback__)
    except Exception:
        pass


def _card_for(w):
    """从任意子控件向上找到带 card_idx 的卡片 frame；找不到返回 None。"""
    try:
        while w is not None:
            if getattr(w, 'card_idx', None) is not None:
                return w
            w = w.master
    except Exception:
        pass
    return None


def enable_dpi_awareness():
    if os.name != 'nt':
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)      # 系统级 DPI 感知
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception as e:
        log('dpi aware err %s' % e)


def init_scale(root):
    """按当前显示器 DPI 设定缩放比（1.0 = 96dpi）。"""
    try:
        force = os.environ.get('MEDIA_SCALE', '').strip()
        if force:
            DPI['s'] = max(1.0, min(3.0, float(force)))
            try:
                root.tk.call('tk', 'scaling', 1.3333 * DPI['s'])   # 强制缩放时字号也跟着走
            except Exception:
                pass
            return
        dpi = root.winfo_fpixels('1i')
        DPI['s'] = max(1.0, min(3.0, float(dpi) / 96.0))
    except Exception as e:
        DPI['s'] = 1.0
        log('init_scale err %s' % e)


def _sc(kw, keys):
    out = dict(kw)
    for k in keys:
        if k not in out:
            continue
        v = out[k]
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            out[k] = z(v)
        elif isinstance(v, tuple):
            out[k] = tuple(z(x) if isinstance(x, (int, float)) else x for x in v)
    return out


_PADK = ('padx', 'pady', 'ipadx', 'ipady')
_PLACEK = ('x', 'y', 'width', 'height', 'bordermode')


def _mk(cls, px=()):
    class W(cls):
        def __init__(self, master=None, cnf={}, **kw):
            super().__init__(master, cnf, **_sc(kw, px))

        def pack(self, cnf={}, **kw):
            return super().pack(cnf, **_sc(kw, _PADK))

        def grid(self, cnf={}, **kw):
            return super().grid(cnf, **_sc(kw, _PADK))

        def place(self, cnf={}, **kw):
            return super().place(cnf, **_sc(kw, _PLACEK))
    W.__name__ = cls.__name__
    return W


class SW(object):
    """按 DPI 缩放过的 tkinter 控件工厂（替代源码里直接用的 tk.Xxx）。"""
    Frame = _mk(tk.Frame, ('width', 'height', 'highlightthickness', 'bd'))
    Canvas = _mk(tk.Canvas, ('width', 'height', 'highlightthickness', 'bd'))
    Label = _mk(tk.Label, ('wraplength', 'highlightthickness'))
    Button = _mk(tk.Button, ('wraplength', 'highlightthickness'))
    Entry = _mk(tk.Entry, ('highlightthickness',))
    Text = _mk(tk.Text, ())
    Listbox = _mk(tk.Listbox, ())
    Checkbutton = _mk(tk.Checkbutton, ('highlightthickness',))
    Scrollbar = _mk(tk.Scrollbar, ('width',))
    Toplevel = _mk(tk.Toplevel, ())
    Menu = _mk(tk.Menu, ())
def like_escape(text):
    """把 LIKE 里的百分号和下划线转义（配合 ESCAPE 使用）。"""
    return (str(text or '').replace('\\', '\\\\')
            .replace('%', '\\%').replace('_', '\\_'))


def is_junk_name(name):
    """macOS 在 SD 卡上生成的 ._xxx（AppleDouble）、.DS_Store，以及 Windows 的 Thumbs.db。"""
    n = (name or '').strip().lower()
    return n.startswith('.') or n in ('thumbs.db', 'desktop.ini')


def find_ffmpeg():
    here = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
    cands = [os.environ.get('MEDIA_FFMPEG', ''),
             os.path.join(here, 'ffmpeg.exe'),
             __import__('shutil').which('ffmpeg')]
    for c in cands:
        if c and os.path.exists(c):
            return c
    return None


FF = find_ffmpeg()


def run_ff(args, timeout=25):
    if not FF:
        return None, b'', b''
    cmd = [FF, '-nostdin', '-hide_banner'] + args
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             creationflags=CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except Exception as e:
        log('spawn err %s' % e)
        return None, b'', b''
    CHILDREN.add(p)
    try:
        out, err = p.communicate(timeout=timeout)
        return p.returncode, out, err
    except subprocess.TimeoutExpired:
        try:
            p.kill()
        except Exception:
            pass
        return None, b'', b''
    finally:
        CHILDREN.discard(p)


def kill_children():
    for p in list(CHILDREN):
        try:
            p.kill()
        except Exception:
            pass
    CHILDREN.clear()


atexit.register(kill_children)


def probe(path):
    dur, res, fps, codec = 0.0, '', '', ''
    kind = kind_of(path)
    if kind in ('image', 'raw'):
        if kind == 'image':
            try:
                from PIL import Image as _I
                with _I.open(path) as im:
                    res = '%dx%d' % im.size
                codec = os.path.splitext(path)[1].lstrip('.').upper()
            except Exception:
                codec = os.path.splitext(path)[1].lstrip('.').upper()
        else:
            codec = 'RAW'
            pj = paired_jpg(path)
            if pj:
                try:
                    from PIL import Image as _I
                    with _I.open(pj) as im:
                        res = '%dx%d' % im.size
                except Exception:
                    pass
        return dur, res, fps, codec
    rc, out, err = run_ff(['-i', path], timeout=15)
    text = err.decode('utf-8', 'ignore')
    m = re.search(r'Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)', text)
    if m:
        dur = round(int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)), 1)
    v = re.search(r'Video:\s*([a-z0-9]+).*?(\d{2,5})x(\d{2,5})', text, re.I)
    if v:
        codec = v.group(1).upper()
        res = f'{v.group(2)}x{v.group(3)}'
    f = re.search(r'(\d+(?:\.\d+)?)\s*fps', text)
    if f:
        fps = f.group(1)
    return dur, res, fps, codec


def fps_of(fps):
    try:
        v = float(fps)
    except Exception:
        return ''
    if abs(v - round(v)) < 0.01:
        return f'{int(round(v))}fps'
    return f'{v:.2f}'.rstrip('0').rstrip('.') + 'fps'


def badge_of(res):
    try:
        w = int(str(res).split('x')[0])
    except Exception:
        return ''
    return '4K' if w >= 3840 else ('2.7K' if w >= 2688 else ('1080P' if w >= 1920 else ('720P' if w >= 1280 else '')))


def auto_backup_db():
    """每天第一次启动时备份一次库，保留最近 7 份（每份约 0.1~1 MB）。"""
    try:
        if not os.path.exists(DB):
            return
        bdir = os.path.join(APP_DIR, 'backup')
        os.makedirs(bdir, exist_ok=True)
        today = time.strftime('%Y%m%d')
        target = os.path.join(bdir, 'media-daily-%s.db' % today)
        if os.path.exists(target):
            return
        shutil.copy2(DB, target)
        olds = sorted(f for f in os.listdir(bdir) if f.startswith('media-daily-'))
        for f in olds[:-7]:
            try:
                os.remove(os.path.join(bdir, f))
            except Exception:
                pass
        log('daily backup ok: %s' % os.path.basename(target))
    except Exception as e:
        log('daily backup failed: %s' % e)


def media_root():
    """素材存放根目录：便携模式下用程序目录，否则用 D:\\素材。"""
    if os.path.exists(os.path.join(_EXE_DIR, 'portable.txt')):
        return os.path.join(_EXE_DIR, '素材')
    return r'D:\素材'


def db():
    os.makedirs(APP_DIR, exist_ok=True)
    os.makedirs(TH, exist_ok=True)
    con = sqlite3.connect(DB)
    try:
        con.execute('PRAGMA journal_mode=WAL')       # 读写不互相阻塞，界面更跟手
        con.execute('PRAGMA synchronous=NORMAL')
    except Exception:
        pass
    con.execute('''CREATE TABLE IF NOT EXISTS items(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        path TEXT UNIQUE, name TEXT, project TEXT, grp TEXT, tags TEXT, note TEXT,
        dur REAL, res TEXT, fps TEXT, codec TEXT, size INTEGER, mtime REAL, added REAL)''')
    cols = [r[1] for r in con.execute('PRAGMA table_info(items)')]
    for c, t in (('fps', 'TEXT'), ('codec', 'TEXT'), ('rating', 'INTEGER DEFAULT 0'),
                 ('vol', 'TEXT'), ('touched', 'REAL'),
                 ('cam_rating', 'INTEGER DEFAULT 0'), ('cam_label', 'TEXT'), ('camera', 'TEXT'),
                 ('dhash', 'TEXT'), ('sort_order', 'INTEGER')):
        if c not in cols:
            con.execute(f'ALTER TABLE items ADD COLUMN {c} {t}')
    con.execute('CREATE TABLE IF NOT EXISTS projects(name TEXT PRIMARY KEY, cover TEXT, '
                'archived INTEGER DEFAULT 0)')
    pcols = [r[1] for r in con.execute('PRAGMA table_info(projects)')]
    if 'archived' not in pcols:
        con.execute('ALTER TABLE projects ADD COLUMN archived INTEGER DEFAULT 0')
    try:
        con.execute('CREATE INDEX IF NOT EXISTS idx_items_project ON items(project)')
        con.execute('CREATE INDEX IF NOT EXISTS idx_items_rating ON items(rating)')
        con.execute('CREATE INDEX IF NOT EXISTS idx_items_res ON items(res)')
    except Exception:
        pass
    con.execute('''CREATE TABLE IF NOT EXISTS shots(
        id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, seq TEXT, descr TEXT,
        status TEXT, note TEXT, cams TEXT, ord INTEGER)''')
    con.execute('CREATE TABLE IF NOT EXISTS tag_groups(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, options TEXT, ord INTEGER)')
    con.execute('CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT)')
    if con.execute('SELECT COUNT(*) FROM tag_groups').fetchone()[0] == 0:
        for i, (g, opts) in enumerate([('色彩', ['D-Log', 'D-Log M', 'S-Log3', 'HLG', '普通']),
                                       ('景别', ['远景', '全景', '中景', '近景', '特写']),
                                       ('运镜', ['固定', '推', '拉', '摇', '移', '跟', '升降', '环绕']),
                                       ('机位', ['航拍', '手持', '三脚架', '滑轨']),
                                       ('状态', ['可用', '精选', '废片', '待剪'])]):
            con.execute('INSERT INTO tag_groups(name, options, ord) VALUES(?,?,?)', (g, ','.join(opts), i))
    con.commit()
    return con


_HEAD_CACHE = {}


def file_head_hash(path, nbytes=262144):
    """读文件头 256KB 做 MD5，用来区分「同名同大小同 mtime」的副本。

    结果按 (路径, 大小, mtime) 缓存，渲染时不会反复读盘。
    """
    try:
        st = os.stat(path)
        key = (path, st.st_size, int(st.st_mtime))
        hit = _HEAD_CACHE.get(key)
        if hit:
            return hit
        h = hashlib.md5()
        with open(path, 'rb') as fh:
            h.update(fh.read(nbytes))
        val = h.hexdigest()[:12]
        if len(_HEAD_CACHE) > 2000:
            _HEAD_CACHE.clear()
        _HEAD_CACHE[key] = val
        return val
    except Exception:
        return ''


_XMP_RATING = re.compile(r'xmp:Rating[>="\s]+(-?\d+)')
_XMP_LABEL = re.compile(r'xmp:Label[>="\s]+([^"<>\r\n]{1,20})')
_XMP_MAKE = re.compile(r'tiff:Make[>="\s]+([^"<>\r\n]{1,40})')
_XMP_MODEL = re.compile(r'tiff:Model[>="\s]+([^"<>\r\n]{1,60})')


def camera_meta(path):
    """读机内评分/颜色标签/相机品牌型号。

    相机只是把星级写进文件的 EXIF(0x4746) 或 XMP(xmp:Rating)——
    JPG/部分 RAW 用 Pillow 读 EXIF；CR3 这类容器 Pillow 打不开，退化成扫 XMP 字符串。
    返回 {'rating':0-5, 'label':'', 'make':'', 'model':''}
    """
    out = {'rating': 0, 'label': '', 'make': '', 'model': ''}
    kind = kind_of(path)
    if kind == 'video':
        return out                     # 视频没有通用评分标准
    try:
        from PIL import Image
        with Image.open(path) as im:
            ex = None
            try:
                ex = im.getexif()
            except Exception:
                ex = None
            if ex:
                try:
                    out['make'] = str(ex.get(0x010F) or '').strip()
                    out['model'] = str(ex.get(0x0110) or '').strip()
                    r = ex.get(0x4746)     # Rating（0-5）
                    if r is not None:
                        out['rating'] = max(0, min(5, int(r)))
                except Exception:
                    pass
            # JPEG 的 XMP 在 info['xmp'] 里
            try:
                xmp = im.info.get('xmp') or b''
                if isinstance(xmp, bytes):
                    xmp = xmp.decode('utf-8', 'ignore')
                if xmp:
                    m = _XMP_RATING.search(xmp)
                    if m and not out['rating']:
                        out['rating'] = max(0, min(5, int(m.group(1))))
                    m = _XMP_LABEL.search(xmp)
                    if m:
                        out['label'] = m.group(1).strip()
                    if not out['make']:
                        m = _XMP_MAKE.search(xmp)
                        if m:
                            out['make'] = m.group(1).strip()
                    if not out['model']:
                        m = _XMP_MODEL.search(xmp)
                        if m:
                            out['model'] = m.group(1).strip()
            except Exception:
                pass
    except Exception:
        pass
    # 兜底：扫文件头找 XMP（CR3/NEF/ARW 等容器）
    if not (out['rating'] or out['model']):
        try:
            with open(path, 'rb') as fh:
                head = fh.read(3 << 20)
            txt = head.decode('utf-8', 'ignore')
            m = _XMP_RATING.search(txt)
            if m:
                out['rating'] = max(0, min(5, int(m.group(1))))
            m = _XMP_LABEL.search(txt)
            if m and not out['label']:
                out['label'] = m.group(1).strip()
            m = _XMP_MAKE.search(txt)
            if m and not out['make']:
                out['make'] = m.group(1).strip()
            m = _XMP_MODEL.search(txt)
            if m and not out['model']:
                out['model'] = m.group(1).strip()
        except Exception as e:
            log('camera_meta err %s' % e)
    # 型号里常常已经带品牌（"Canon EOS R5" / "NIKON Z 8"），去重一下
    if out['make'] and out['model'].lower().startswith(out['make'].lower()):
        out['make'] = ''
    return out


_RC_CACHE = {}


def rounded_card_image(w, h, radius, fill, outline):
    """生成一张圆角卡片底图（含 1px 描边），缓存复用；radius=0 时返回 None。"""
    if radius <= 0 or w < 8 or h < 8:
        return None
    key = (w, h, radius, fill, outline)
    hit = _RC_CACHE.get(key)
    if hit:
        return hit
    try:
        from PIL import Image as _I, ImageDraw
        im = _I.new('RGB', (w, h), fill)
        mask = _I.new('L', (w, h), 0)
        d = ImageDraw.Draw(mask)
        d.rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
        out = _I.new('RGB', (w, h), fill)
        d2 = ImageDraw.Draw(out)
        d2.rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, outline=outline)
        out.paste(im, (0, 0), mask)
        # 圆角外面涂成背景色，避免出现黑角
        canvas = _I.new('RGB', (w, h), BG)
        canvas.paste(out, (0, 0), mask)
        os.makedirs(TH, exist_ok=True)
        # Tk 的 PhotoImage 只认 PNG/GIF/PPM，不能存 JPEG
        dst = os.path.join(TH, 'rc_%dx%d_%d_%s.png' % (w, h, radius,
                                                      hashlib.md5((fill + outline).encode()).hexdigest()[:8]))
        canvas.save(dst, 'PNG')
        if len(_RC_CACHE) > 300:
            _RC_CACHE.clear()
        _RC_CACHE[key] = dst
        return dst
    except Exception as e:
        log('rounded card err %s' % e)
        return None


def image_dhash(path):
    """感知哈希（dHash 64 位，返回 16 位十六进制串；失败返回 ''）。

    9x8 灰度 → 相邻像素比较 → 64 bit。连拍/轻微调色/缩放后仍然命中，
    完全不同的画面距离很大。
    """
    try:
        p = path
        if kind_of(p) == 'raw':
            p = paired_jpg(p) or p
        if not os.path.exists(p):
            return ''
        from PIL import Image as _I
        with _I.open(p) as im:
            g = im.convert('L').resize((9, 8), _I.LANCZOS)
        px = list(g.getdata())
        bits = 0
        for row in range(8):
            for col in range(8):
                l = px[row * 9 + col]
                r = px[row * 9 + col + 1]
                bits = (bits << 1) | (1 if l > r else 0)
        return '%016x' % bits
    except Exception as e:
        log('dhash err %s: %s' % (os.path.basename(path or ''), e))
        return ''


def hamming(a, b):
    try:
        return bin(int(a, 16) ^ int(b, 16)).count('1')
    except Exception:
        return 64


def drive_has_recycle_bin(path):
    """这个盘有没有回收站（NTFS/ReFS 本地盘才有；FAT32/exFAT/网络盘没有）。"""
    try:
        if str(path).startswith('\\\\'):
            return False
        d = drive_of(path)
        if not d:
            return False
        import ctypes
        from ctypes import wintypes
        fs = ctypes.create_unicode_buffer(261)
        vol = ctypes.create_unicode_buffer(261)
        sn = wintypes.DWORD()
        ml = wintypes.DWORD()
        fl = wintypes.DWORD()
        ok = ctypes.windll.kernel32.GetVolumeInformationW(
            d + '\\', vol, 261, ctypes.byref(sn), ctypes.byref(ml), ctypes.byref(fl), fs, 261)
        if not ok:
            return False
        return fs.value.upper() in ('NTFS', 'REFS')
    except Exception:
        return False


def recycle_files(paths):
    """把文件移到回收站（可还原）。

    返回 (成功列表, 失败列表, 是否被中止)。绝不静默永久删除：
    盘不支持回收站的文件由调用方决定怎么处理。
    """
    if not paths:
        return [], [], False
    try:
        import ctypes
        from ctypes import wintypes
        buf = ''.join(p + '\0' for p in paths) + '\0'

        class SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [('hwnd', wintypes.HWND), ('wFunc', wintypes.UINT),
                        ('pFrom', ctypes.c_wchar_p), ('pTo', ctypes.c_wchar_p),
                        ('fFlags', ctypes.c_ushort), ('fAnyOperationsAborted', wintypes.BOOL),
                        ('hNameMappings', ctypes.c_void_p), ('lpszProgressTitle', ctypes.c_wchar_p)]

        op = SHFILEOPSTRUCTW()
        op.wFunc = 3
        op.pFrom = buf
        op.fFlags = 0x0040 | 0x0010 | 0x0004
        rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        aborted = bool(op.fAnyOperationsAborted)
        if rc != 0:
            log('recycle rc=%s' % rc)
            return [], list(paths), aborted
        # 看文件是否真的不见了（消失=进了回收站）
        gone = [p for p in paths if not os.path.exists(p)]
        left = [p for p in paths if os.path.exists(p)]
        return gone, left, aborted
    except Exception as e:
        log('recycle err %s' % e)
        return [], list(paths), True


def fake_bin_move(paths):
    """盘上没有回收站（U盘/内存卡/FAT32/网络盘）时，把文件挪进同盘根的「素材库回收站」文件夹。

    不是永久删除：文件原样躺在盘上，拖回去就能还原。
    返回 (成功列表, 失败列表)。
    """
    ok, bad = [], []
    for p in paths:
        try:
            d = drive_of(p)
            if not d:
                bad.append(p)
                continue
            bin_dir = os.path.join(d + os.sep, '素材库回收站')
            os.makedirs(bin_dir, exist_ok=True)
            name = os.path.basename(p)
            dst = os.path.join(bin_dir, name)
            if os.path.exists(dst):
                stem, ext = os.path.splitext(name)
                dst = os.path.join(bin_dir, '%s_%s%s' % (stem, time.strftime('%m%d%H%M%S'), ext))
            shutil.move(p, dst)
            ok.append(p)
        except Exception as e:
            log('fake bin err %s %s' % (p, e))
            bad.append(p)
    return ok, bad


def _legacy_recycle_files(paths):
    if not paths:
        return 0
    ok = 0
    try:
        import ctypes
        from ctypes import wintypes
        # 一次性拼成双 \0 结尾的宽字符串列表
        buf = ''.join(p + '\0' for p in paths) + '\0'
        class SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [('hwnd', wintypes.HWND), ('wFunc', wintypes.UINT),
                        ('pFrom', ctypes.c_wchar_p), ('pTo', ctypes.c_wchar_p),
                        ('fFlags', ctypes.c_ushort), ('fAnyOperationsAborted', wintypes.BOOL),
                        ('hNameMappings', ctypes.c_void_p), ('lpszProgressTitle', ctypes.c_wchar_p)]
        op = SHFILEOPSTRUCTW()
        op.wFunc = 3                 # FO_DELETE
        op.pFrom = buf
        op.fFlags = 0x0040 | 0x0010 | 0x0004   # ALLOWUNDO | NOCONFIRMATION | SILENT
        rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        if rc == 0:
            ok = len(paths)
        else:
            log('recycle rc=%s' % rc)
    except Exception as e:
        log('recycle err %s' % e)
    return ok


def thumb_key(path, wid):
    """缩略图缓存 key：文件名+大小+修改时间+文件头哈希+宽度（不含路径，搬库后仍有效）。"""
    try:
        st = os.stat(path)
        return hashlib.md5(('%s|%d|%d|%s|%d' % (os.path.basename(path), st.st_size,
                                                int(st.st_mtime), file_head_hash(path),
                                                wid)).encode('utf-8', 'ignore')).hexdigest()
    except Exception:
        return hashlib.md5((os.path.basename(path or '') + str(wid)).encode('utf-8', 'ignore')).hexdigest()


def thumb(path, wid=0):
    wid = wid or z(520)
    key = thumb_key(path, wid)
    dst = os.path.join(TH, key + '.jpg')
    if os.path.exists(dst) and os.path.getsize(dst) > 500:
        return dst
    os.makedirs(TH, exist_ok=True)
    kind = kind_of(path)
    if kind in ('image', 'raw'):
        src = path if kind == 'image' else paired_jpg(path)
        if not src:
            return None                      # RAW 没有配对 JPG：交给卡片画占位
        try:
            from PIL import Image as _I
            with _I.open(src) as im:
                im = im.convert('RGB')
                im.thumbnail((wid, wid))
                im.save(dst, 'JPEG', quality=82)
            if os.path.getsize(dst) > 500:
                _TH_WRITES[0] += 1
                if _TH_WRITES[0] % 60 == 0:
                    trim_thumbs()
                return dst
        except Exception as e:
            log('thumb image err %s' % e)
        return None
    tail = ['-frames:v', '1', '-vf', f'scale={wid}:-2', '-f', 'image2pipe', '-vcodec', 'mjpeg', '-']
    # 先硬解（实测 1.65 s → 1.08 s/张），走不通再整体软解重试一轮
    for hw in (['-hwaccel', 'd3d11va'], []):
        for ss in ('2', '0.5', '0'):
            rc, out, err = run_ff(hw + ['-loglevel', 'error', '-ss', ss, '-i', path] + tail, timeout=25)
            if out and len(out) > 500:
                with open(dst, 'wb') as fh:
                    fh.write(out)
                _TH_WRITES[0] += 1
                if _TH_WRITES[0] % 60 == 0:
                    trim_thumbs()
                return dst
    return None


_SHOWN_CACHE = {}


def _atomic_replace(tmp, dst, tries=6):
    """把 tmp 改名成 dst。别的线程/杀软正占着时重试，实在不行就 copy 再删。"""
    for i in range(tries):
        try:
            os.replace(tmp, dst)
            return True
        except Exception as e:
            if i == tries - 1:
                try:
                    shutil.copyfile(tmp, dst)
                    os.remove(tmp)
                    return True
                except Exception as e2:
                    log('atomic replace err %s %s' % (e, e2))
                    try:
                        os.remove(tmp)
                    except Exception:
                        pass
                    return False
            time.sleep(0.05 * (i + 1))
    return False


def thumb_shown(jpg, w, h):
    """把缓存 jpg 缩成恰好 w×h 的 PNG（留边填背景色），供 Tk 直接原生解码。

    这一步纯 PIL，放在缩略图 worker 线程里做；主线程只 `tk.PhotoImage(file=png)`，
    不用再在主线程 decode/resize（那是列表卡顿的主要来源）。
    """
    if not jpg or not os.path.exists(jpg):
        return None
    try:
        w, h = int(w), int(h)
    except Exception:
        return None
    if w < 4 or h < 4:
        return None
    key = '%s_%dx%d' % (os.path.basename(jpg), w, h)
    dst = os.path.join(TH, 'sh_' + hashlib.md5(key.encode('utf-8', 'ignore')).hexdigest() + '.png')
    if os.path.exists(dst) and os.path.getsize(dst) > 200:
        return dst
    try:
        from PIL import Image as _I
        os.makedirs(TH, exist_ok=True)
        with _I.open(jpg) as im:
            im = im.convert('RGB')
            im.thumbnail((w, h))
            canvas = _I.new('RGB', (w, h), (5, 7, 10))
            canvas.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
            tmp = '%s.%d_%d.tmp' % (dst, os.getpid(), threading.get_ident())
            canvas.save(tmp, 'PNG')
            _atomic_replace(tmp, dst)
        if len(_SHOWN_CACHE) > 400:
            _SHOWN_CACHE.clear()
        _SHOWN_CACHE[key] = dst
        return dst
    except Exception as e:
        log('thumb shown err %s' % e)
        return None


def filmstrip(path, dur, n=6, wid=0, h=0):
    """时间轴缩略图：逐帧抽取后用 PIL 拼成一条，避免 ffmpeg tile 不稳。"""
    from io import BytesIO
    wid = wid or z(200)
    h = h or z(68)
    try:
        _st = os.stat(path)
        _base = '%s|%d|%d|%s' % (os.path.basename(path), _st.st_size, int(_st.st_mtime),
                                  file_head_hash(path))
    except Exception:
        _base = os.path.basename(path or '')
    key = hashlib.md5((_base + '|strip4|' + str(n) + '|' + str(wid) + '|' + str(h)).encode('utf-8', 'ignore')).hexdigest()
    dst = os.path.join(STRIP, key + '.jpg')
    os.makedirs(STRIP, exist_ok=True)
    if os.path.exists(dst) and os.path.getsize(dst) > 1000:
        return dst
    dur = max(1.0, float(dur or 1))
    frames = []
    for i in range(n):
        t = dur * (i + 0.5) / n
        args = ['-loglevel', 'error', '-ss', f'{t:.2f}', '-i', path,
                '-frames:v', '1', '-vf', f'scale={wid}:-2',
                '-f', 'image2pipe', '-vcodec', 'mjpeg', '-']
        rc, out, err = run_ff(['-hwaccel', 'd3d11va'] + args, timeout=25)
        if not out or len(out) <= 500:
            rc, out, err = run_ff(args, timeout=25)
        if out and len(out) > 500:
            try:
                im = Image.open(BytesIO(out)).convert('RGB')
                im = im.resize((wid, h))
                frames.append(im)
            except Exception:
                pass
    if not frames:
        return None
    W = wid * len(frames) + 2 * (len(frames) - 1)
    strip = Image.new('RGB', (W, h), (10, 14, 20))
    x = 0
    for im in frames:
        strip.paste(im, (x, 0))
        x += wid + 2
    strip.save(dst, quality=88)
    return dst


DISK_PERIODS = [('7', '7 天'), ('14', '14 天'), ('30', '30 天'), ('60', '60 天'),
                ('90', '90 天'), ('0', '手动')]
DISK_PERIOD_WARN_DAYS = 60      # 超过这个天数就提醒「间隔太长」

PS_DISKS = (
    "$ErrorActionPreference='SilentlyContinue';"
    "$d = Get-PhysicalDisk | Select-Object DeviceId,FriendlyName,MediaType,BusType,Size,HealthStatus;"
    "$p = Get-Partition | Where-Object { $_.DriveLetter } | Select-Object DiskNumber,DriveLetter;"
    "$d | ConvertTo-Json -Compress; '@@PARTS@@'; $p | ConvertTo-Json -Compress"
)

PS_RELIABILITY = (
    "$ErrorActionPreference='Stop';"
    "try { Get-PhysicalDisk | Get-StorageReliabilityCounter |"
    " Select-Object DeviceId,Temperature,PowerOnHours,ReadErrorsTotal,WriteErrorsTotal,Wear |"
    " ConvertTo-Json -Compress; '@@OK@@' } catch { '@@FAIL@@' }"
)


def run_ps(script, timeout=30):
    """跑一段 PowerShell，返回 stdout 文本；失败返回空串。"""
    try:
        import subprocess
        p = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', script],
                           capture_output=True, timeout=timeout,
                           creationflags=CREATE_NO_WINDOW if os.name == 'nt' else 0)
        return (p.stdout or b'').decode('utf-8', 'replace').strip()
    except Exception as e:
        log('run_ps err %s' % e)
        return ''


AUDIO_DIR = os.path.join(APP_DIR, 'audio')


def mci_send(cmd, size=512):
    """调 Windows MCI。返回 (rc, 文本)。"""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(size)
        rc = ctypes.windll.winmm.mciSendStringW(cmd, buf, size, None)
        return rc, buf.value
    except Exception as e:
        log('mci err %s' % e)
        return -1, ''


class AudioClip:
    """用 waveaudio 设备播 WAV；支持 seek/stop，够预览用。"""

    def __init__(self):
        # 每个实例一个别名：详情页和打标弹窗同时播时不会互相顶掉 MCI 句柄
        self.alias = 'tfpv_%x' % (id(self) & 0xffffff)
        self.opened = False

    def open(self, wav):
        self.close()
        rc, _ = mci_send('open "%s" type waveaudio alias %s' % (wav, self.alias))
        if rc == 0:
            mci_send('set %s time format ms' % self.alias)
            self.opened = True
        else:
            log('audio open failed rc=%s' % rc)
        return self.opened

    def play(self, start_ms=0):
        if not self.opened:
            return
        mci_send('seek %s to %d' % (self.alias, max(0, int(start_ms))))
        mci_send('play %s' % self.alias)

    def stop(self):
        if self.opened:
            mci_send('stop %s' % self.alias)

    def close(self):
        if self.opened:
            mci_send('stop %s' % self.alias)
            mci_send('close %s' % self.alias)
            self.opened = False


def audio_wav(path, start=0.0, length=600):
    """把音轨抽成 WAV 并缓存；没有音轨/失败写 .none 标记，避免反复重试。"""
    try:
        st = os.stat(path)
        key = hashlib.md5(('%s|%d|%d|%s|a3|%d|%d' % (os.path.basename(path), st.st_size,
                                                      int(st.st_mtime), file_head_hash(path),
                                                      int(start), int(length))).encode('utf-8', 'ignore')).hexdigest()
    except Exception:
        return ''
    try:
        os.makedirs(AUDIO_DIR, exist_ok=True)
    except Exception:
        return ''
    out = os.path.join(AUDIO_DIR, key + '.wav')
    if os.path.exists(out) and os.path.getsize(out) > 2000:
        return out
    bad = os.path.join(AUDIO_DIR, key + '.none')
    if os.path.exists(bad):
        return ''
    if not FF:
        return ''
    tmp = out + '.part'
    ok, no_audio = False, False
    try:
        # 让 ffmpeg 写到 stdout、由 Python 落盘：子进程只读文件、不写文件，最不容易被拦
        p = subprocess.Popen([FF, '-nostdin', '-hide_banner', '-loglevel', 'error',
                              '-ss', '%.2f' % max(0.0, float(start)),
                              '-i', path, '-vn', '-ac', '1', '-ar', '22050',
                              '-t', str(int(length)), '-f', 's16le', '-acodec', 'pcm_s16le', '-'],
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE,
                             creationflags=CREATE_NO_WINDOW if os.name == 'nt' else 0)
        # 管道里的 WAV 头写不出真实长度，MCI 会拒收；先拿裸 PCM，再自己封 WAV 头
        CHILDREN.add(p)
        # communicate 带超时：ffmpeg 卡住时不会把线程永远堵在 read 上
        try:
            raw, eraw = p.communicate(timeout=120)
            rc = p.returncode
        except subprocess.TimeoutExpired:
            try:
                p.kill()
                p.communicate(timeout=5)
            except Exception:
                pass
            raw, eraw, rc = b'', b'', -1
        finally:
            CHILDREN.discard(p)
        import wave as _wave
        with _wave.open(tmp, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(22050)
            wf.writeframes(raw or b'')
        err = (eraw or b'').decode('utf-8', 'replace')
        ok = (rc == 0 and os.path.exists(tmp) and os.path.getsize(tmp) > 2000)
        # 只有明确「没有音轨」才写负缓存；超时/占用等失败留着重试
        no_audio = (not ok) and bool(err) and (
            'does not contain any stream' in err or 'Output file is empty' in err
            or 'matches no streams' in err)
    except Exception as e:
        log('audio extract err %s' % e)
        ok, no_audio = False, False
    if ok:
        try:
            os.replace(tmp, out)
            trim_audio_cache()
            return out
        except Exception:
            pass
    try:
        os.remove(tmp)
    except Exception:
        pass
    if no_audio:
        try:
            open(bad, 'w').close()
        except Exception:
            pass
        log('audio none: %s' % os.path.basename(path))
    return ''


_TH_WRITES = [0]


def trim_thumbs(max_bytes=1536 * 1048576):
    """缩略图缓存按总大小做 LRU，别让它无限涨。"""
    try:
        items = []
        for fn in os.listdir(TH):
            p_ = os.path.join(TH, fn)
            try:
                items.append((os.path.getmtime(p_), os.path.getsize(p_), p_))
            except Exception:
                pass
    except Exception:
        return 0
    total = sum(sz for _, sz, _ in items)
    if total <= max_bytes:
        return 0
    removed = 0
    for _, sz, p_ in sorted(items):
        if total <= max_bytes:
            break
        try:
            os.remove(p_)
            total -= sz
            removed += 1
        except Exception:
            pass
    return removed


def trim_audio_cache(max_bytes=512 * 1048576):
    """音频缓存按总大小做 LRU：超了就从最旧的开始删。"""
    try:
        items = []
        for fn in os.listdir(AUDIO_DIR):
            p = os.path.join(AUDIO_DIR, fn)
            try:
                items.append((os.path.getmtime(p), os.path.getsize(p), p))
            except Exception:
                pass
    except Exception:
        return 0
    total = sum(sz for _, sz, _ in items)
    if total <= max_bytes:
        return 0
    removed = 0
    for _, sz, p in sorted(items):
        if total <= max_bytes:
            break
        try:
            os.remove(p)
            total -= sz
            removed += 1
        except Exception:
            pass
    if removed:
        log('audio lru: removed %d files, now %.1f MB' % (removed, total / 1048576.0))
    return removed


def verify_copy(src, dst, expect=0):
    """复制后的校验：以源文件实际大小为准（库里的 size 可能是 0 或过期）。

    返回 (是否可信, 说明)。说明非空但可信时，只是提醒库记录与实际不符。
    """
    try:
        ss = os.path.getsize(src)
        ds = os.path.getsize(dst)
    except Exception as e:
        return False, '读不到文件大小：%s' % e
    if ss != ds:
        return False, '大小不一致：目标 %d / 源 %d' % (ds, ss)
    if expect and int(expect) != ss:
        return True, '库记录大小与实际不同（%d vs %d）' % (int(expect), ss)
    return True, ''


def transfer_space_ok(dst_root, need):
    """转移前空间预检：need 为需要复制的字节数。返回 (是否够, 可用字节)。

    可用空间读不到（free=0）时不拦，交给实际复制报错；否则按 98% 上限卡。
    """
    try:
        free = shutil.disk_usage(dst_root).free
    except Exception:
        free = 0
    return (not free) or (need <= free * 0.98), free


def read_probe(path, mb=1):
    """读文件头/中/尾各 1MB，返回 (是否成功, 耗时毫秒, 错误信息)。用于发现读取失败/坏块。"""
    try:
        sz = os.path.getsize(path)
        chunk = mb * 1048576
        t0 = time.time()
        with open(path, 'rb') as f:
            f.read(min(chunk, sz))
            if sz > chunk * 2:
                f.seek(sz // 2)
                f.read(chunk)
                f.seek(max(0, sz - chunk))
                f.read(chunk)
        return True, (time.time() - t0) * 1000.0, ''
    except Exception as e:
        return False, 0.0, str(e)


def fmt_time(sec):
    """秒 → mm:ss.c（超过 1 小时自动带 hh:）。"""
    t = max(0.0, float(sec or 0))
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return ('%d:%02d:%05.2f' % (h, m, s)) if h else ('%02d:%05.2f' % (m, s))


def grab_frame(path, t, width=0, quality=3):
    """取指定时间的一帧（走管道，Python 落盘）。

    实测（本机 4K HEVC）：纯软解精确 seek 约 1.0~1.3 s/帧；加 -hwaccel d3d11va 约
    0.66~0.86 s/帧，且与软解逐像素一致。另测过 -skip_frame nokey：只要 0.25 s，但
    HEVC open GOP 下会吐出缺参考帧的残片（整张黑雾），已确认不可用于预览。
    硬解不被支持时自动回退软解。
    """
    width = width or z(1000)
    base = ['-ss', '%.3f' % max(0.0, float(t)), '-i', path, '-frames:v', '1',
            '-vf', 'scale=%d:-2' % width, '-q:v', str(quality),
            '-f', 'image2pipe', '-vcodec', 'mjpeg', '-']
    rc, out, err = run_ff(['-hwaccel', 'd3d11va'] + base, timeout=30)
    if not out or len(out) <= 1000:
        rc, out, err = run_ff(base, timeout=30)
    return out if (out and len(out) > 400) else None


class App:
    def __init__(self, root):
        self.root = root
        init_scale(root)
        self.con = db()
        auto_backup_db()
        self.items = []
        self.projects = []
        self.cur = None
        self.project = ''          # 当前项目，'' = 项目页
        self.res_filter = ''
        self.rating_filter = ''
        self.cam_filter = ''               # 机型（相机型号）
        self.cs_filter = ''                # 色彩（Log 曲线）
        self.tag_filter = {}
        self.tag_groups = self.load_tag_groups()
        self.kw = ''
        self.pending = []  # 兼容旧代码，已不再使用
        self.imgs = {}
        self.multi = False
        self.selected = set()
        self.sort_key = 'default'
        self.proj_view = 'active'          # active / past / all
        self.search_all = False            # 搜索是否跨项目
        self.kind_filter = ''               # '' / 'video' / 'image'
        self._undo = []
        self._return_scroll = None
        self._return_id = None
        self.cols = 3
        self.pcols = 3
        self._q = queue.Queue()
        self._thumb_req = queue.Queue()
        self._thumb_pri = queue.Queue()
        self._pending_thumbs = []
        # 详情页播放器状态
        self.page = 'projects'
        self.d_path = ''
        self.d_dur = 0.0
        self.d_fps = 0.0
        self.d_total = 0
        self.d_frame = 0
        self.d_time = 0.0
        self._seek = {'gen': 0, 'busy': False, 'pending': None, 'seq': 0, 'shown': 0}
        self.audio = AudioClip()
        self.audio_on = (self.get_setting('preview_sound', '0') == '1')
        self._audio_win = (0.0, 0.0)
        self._fcache = collections.OrderedDict()
        self._tl_after = None
        self._tl_drag = False
        self.d_playing = False
        self._player = None
        self._play_gen = 0
        self._play_q = None
        self._play_t0 = 0.0
        self._play_start = 0.0
        self._play_fps = 10
        self._play_frames = 0
        self._play_after = None
        self.kb_idx = 0
        self.kb_active = False
        self.cards = []
        self.health = None
        self._chip_bg = '#1c2229'
        self._start_thumb_worker()
        self.root.report_callback_exception = self._cb_exc
        self.build()
        self.root.after(60, self._poll_q)
        self.show_projects()
        self.root.after(1000, self.start_health_bg)
        self.root.after(4000, self._startup_disk_reminder)
        self.root.after(5000, self.startup_vol_hint)
        if not IS_PORTABLE:
            self.root.after(6000, self._usb_watch)

    def _install_drop(self):
        """让窗口接受资源管理器拖进来的文件（Windows WM_DROPFILES）。失败就退回 Ctrl+V。"""
        try:
            import ctypes
            from ctypes import wintypes
            u, sh = ctypes.windll.user32, ctypes.windll.shell32
            WPARAM = ctypes.c_uint64
            LPARAM = ctypes.c_int64
            u.GetParent.argtypes = [wintypes.HWND]
            u.GetParent.restype = wintypes.HWND
            u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
            u.SetWindowLongPtrW.restype = ctypes.c_void_p
            u.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, ctypes.c_uint,
                                          WPARAM, LPARAM]
            u.CallWindowProcW.restype = LPARAM
            sh.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
            sh.DragAcceptFiles.restype = None
            sh.DragQueryFileW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_wchar_p,
                                          ctypes.c_uint]
            sh.DragQueryFileW.restype = ctypes.c_uint
            sh.DragFinish.argtypes = [ctypes.c_void_p]
            sh.DragFinish.restype = None
            hwnd = int(self.root.winfo_id())
            parent = u.GetParent(hwnd) or hwnd
            self._drop_hwnd = parent
            u.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
            u.GetWindowLongPtrW.restype = ctypes.c_void_p
            self._drop_old = u.GetWindowLongPtrW(parent, -4) or 0   # 只读取旧窗口过程，不改它
            sh.DragAcceptFiles(parent, True)

            WNDPROC = ctypes.WINFUNCTYPE(LPARAM, wintypes.HWND, ctypes.c_uint, WPARAM, LPARAM)
            WM_DROPFILES = 0x0233

            def _proc(h, msg, wp, lp):
                if msg == WM_DROPFILES:
                    try:
                        n = sh.DragQueryFileW(wp, 0xFFFFFFFF, None, 0)
                        buf = ctypes.create_unicode_buffer(32768)
                        paths = []
                        for i in range(n):
                            if sh.DragQueryFileW(wp, i, buf, 32768):
                                paths.append(buf.value)
                        sh.DragFinish(wp)
                        if paths:
                            self.root.after(0, lambda ps=list(paths): self._import_paths(ps))
                    except Exception as e:
                        log('drop err %s' % e)
                    return 0
                return u.CallWindowProcW(ctypes.c_void_p(self._drop_old), h, msg, wp, lp)

            self._drop_proc = WNDPROC(_proc)
            prev = u.SetWindowLongPtrW(parent, -4,
                                       ctypes.cast(self._drop_proc, ctypes.c_void_p))
            if not self._drop_old:
                self._drop_old = prev
            log('drop installed on hwnd=%s' % parent)
        except Exception as e:
            log('drop install failed: %s' % e)

    def _cb_exc(self, etype, value, tb):
        """Tk 回调里的未捕获异常：写日志 + 8 秒内最多弹一次框（以前只写日志，界面零提示）。"""
        log('CBEXC ' + ''.join(traceback.format_exception(etype, value, tb)))
        now = time.time()
        if now - getattr(self, '_exc_popup_ts', 0) < 8:
            return
        self._exc_popup_ts = now
        try:
            messagebox.showerror('操作失败',
                                 '刚才的操作出错了，界面可能没更新。\n\n%s: %s\n\n'
                                 '详细信息已写入 app.log。'
                                 % (getattr(etype, '__name__', 'Error'), str(value)[:300]))
        except Exception:
            pass

    # ---------- 通用 ----------
    IMPORT_MODES = ('each', 'batch', 'none')
    IMPORT_MODE_NAME = {'each': '逐条打标', 'batch': '整批标签', 'none': '不打标'}

    def import_mode(self):
        """导入时的打标方式：each=逐条弹窗 / batch=整批套同一组标签 / none=不打标。

        所有导入入口（扫描、添加、拷卡、拖拽、粘贴）都读这一个设置，
        不再靠「全局开关 + 拷卡页勾选 + 本批标签」三处条件拼结果。
        """
        m = self.get_setting('import_mode', '')
        if m in self.IMPORT_MODES:
            return m
        # 老版本只有 import_dialog=0/1，迁移一次
        old = self.get_setting('import_dialog', '1')
        return 'each' if old == '1' else 'none'

    def import_dialog_enabled(self):
        return self.import_mode() == 'each'

    def _import_btn_text(self):
        return '打标方式：%s' % self.IMPORT_MODE_NAME[self.import_mode()]

    def toggle_import_dialog(self):
        cur = self.import_mode()
        nxt = self.IMPORT_MODES[(self.IMPORT_MODES.index(cur) + 1) % len(self.IMPORT_MODES)]
        self.set_setting('import_mode', nxt)
        self.set_setting('import_dialog', '1' if nxt == 'each' else '0')
        try:
            self.import_btn.config(text=self._import_btn_text(),
                                   fg=(TAG_FG if nxt == 'each' else
                                       (ACCENT if nxt == 'batch' else '#f0b429')))
        except Exception:
            pass
        log('import_mode -> %s' % nxt)
        tip = {'each': '每个视频导入时弹一次窗，可以逐条打标签/打分（图片不弹）',
               'batch': '不再逐条弹窗；用一次选定的标签套给整批（可以在导入时选）',
               'none': '直接入库，谁也不问，最快'}[nxt]
        self._hint('打标方式：%s — %s' % (self.IMPORT_MODE_NAME[nxt], tip))

    def ask_batch_tags(self, parent=None):
        """整批标签模式：导入前问一次要套哪些标签。"""
        dlg = SW.Toplevel(self.root)
        dlg.title('整批标签')
        dlg.geometry('%dx%d+%d+%d' % (z(620), z(300), self.root.winfo_rootx() + z(220),
                                      self.root.winfo_rooty() + z(200)))
        dlg.configure(bg=BG)
        self.popup(dlg)
        SW.Label(dlg, text='这批素材要套哪些标签？', bg=BG, fg=FG,
                 font=('Microsoft YaHei', 11, 'bold')).pack(anchor='w', padx=z(16), pady=(z(14), z(2)))
        SW.Label(dlg, text='留空 = 不打标。同组标签互斥（运镜除外）。', bg=BG, fg=DIM,
                 font=('Microsoft YaHei', 8)).pack(anchor='w', padx=z(16))
        read_tags, picker = self.build_tag_picker(dlg, '')
        picker.pack(fill='x', padx=z(14), pady=z(8))
        res = {'tags': None}

        def ok():
            res['tags'] = read_tags().strip()
            dlg.destroy()

        bar = SW.Frame(dlg, bg=BG)
        bar.pack(fill='x', padx=z(16), pady=(z(4), z(12)))
        SW.Button(bar, text='就用这些', command=ok, bg=ACCENT, fg='white', relief='flat',
                  font=('Microsoft YaHei', 10), padx=z(16), pady=z(5), bd=0,
                  cursor='hand2').pack(side='right')
        SW.Button(bar, text='取消导入', command=dlg.destroy, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=z(14), pady=z(5), bd=0).pack(side='right', padx=z(8))
        self.root.wait_window(dlg)
        return res['tags']

    def get_setting(self, k, default=''):
        r = self.con.execute('SELECT v FROM settings WHERE k=?', (k,)).fetchone()
        return r[0] if r else default

    def set_setting(self, k, v):
        self.con.execute('INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v', (k, str(v)))
        self.con.commit()

    def load_tag_groups(self):
        rows = self.con.execute('SELECT name, options FROM tag_groups ORDER BY ord, id').fetchall()
        return [(n, [o for o in (opts or '').split(',') if o]) for n, opts in rows]

    def save_tag_groups(self):
        self.con.execute('DELETE FROM tag_groups')
        for i, (n, opts) in enumerate(self.tag_groups):
            self.con.execute('INSERT INTO tag_groups(name, options, ord) VALUES(?,?,?)', (n, ','.join(opts), i))
        self.con.commit()

    def _start_thumb_worker(self):
        def worker():
            while True:
                item = None
                try:
                    item = self._thumb_pri.get_nowait()      # 视口内优先
                except queue.Empty:
                    try:
                        item = self._thumb_req.get(timeout=0.5)
                    except queue.Empty:
                        continue
                path, holder = item[0], item[1]
                cb = item[2] if len(item) > 2 else None
                sw_, sh_ = (item[3], item[4]) if len(item) > 4 else (0, 0)
                try:
                    t = thumb(path) if path else None
                except Exception as e:
                    log('thumb worker err %s' % e)
                    t = None
                if t and sw_ and sh_:
                    try:
                        t = thumb_shown(t, sw_, sh_) or None
                    except Exception as e:
                        log('thumb shown worker err %s' % e)
                if cb is not None:
                    self._q.put((lambda _r, f=cb, t2=t: f(t2), None))
                else:
                    self._q.put((lambda _r, h=holder, p2=path, t2=t:
                                 self._apply_thumb(h, p2, t2), None))
        for _ in range(THUMB_WORKERS):
            threading.Thread(target=worker, daemon=True).start()

    def _thumb_pool(self, path, cb, w=0, h=0):
        """把缩略图任务塞进固定线程池（4 条），避免一次开几十条线程抢磁盘。

        传了 w/h 就顺带在 worker 里缩到显示尺寸（省主线程的 PIL）。
        """
        try:
            self._thumb_pri.put((path, None, cb, w, h))
        except Exception as e:
            log('thumb pool err %s' % e)

    def _drain_thumbs(self):
        """切项目/切页时丢掉还在排队的缩略图任务，别让它们继续占 ffmpeg。"""
        for q in (self._thumb_pri, self._thumb_req):
            while True:
                try:
                    q.get_nowait()
                except queue.Empty:
                    break

    def _flush_thumbs(self, canvas, inner):
        """把本页待办缩略图按「是否在视口内」分到两条队列。"""
        jobs, self._pending_thumbs = self._pending_thumbs, []
        if not jobs:
            return
        try:
            inner.update_idletasks()
            ctop = canvas.canvasy(0)
            cbot = ctop + canvas.winfo_height()
        except Exception:
            ctop, cbot = 0, 10 ** 9
        pri, low = [], []
        for job in jobs:
            cover, holder = job[0], job[1]
            if not cover:
                continue
            try:
                y = holder.master.winfo_y()
            except Exception:
                y = 0
            if (y + z(CARD_H) + z(24)) < ctop or y > cbot:
                low.append(job)
            else:
                pri.append(job)
        for it in pri:
            self._thumb_pri.put(it)
        for it in low:
            self._thumb_req.put(it)

    def _photo_cached(self, png):
        """同一张缩略图在网格里出现多次时共用一份 PhotoImage，别重复解码。"""
        cache = getattr(self, '_phcache', None)
        if cache is None:
            cache = self._phcache = {}
        ph = cache.get(png)
        if ph is None:
            ph = tk.PhotoImage(file=png)
            if len(cache) > 600:
                cache.clear()
            cache[png] = ph
        return ph

    def _apply_thumb(self, holder, path, t):
        try:
            if not holder.winfo_exists():
                return
            if not t:
                holder.config(text='无预览')
                return
            if not str(t).lower().endswith('.png'):
                t = thumb_shown(t, z(CARD_W), z(CARD_H))     # 老路径兜底
                if not t:
                    holder.config(text='无预览')
                    return
            ph = self._photo_cached(t)
            self.imgs[path] = ph
            holder.config(image=ph, text='', bg='#05070a')
        except Exception as e:
            log('apply thumb err %s' % e)

    def async_do(self, fn, done, err=None):
        def work():
            try:
                r = fn()
            except Exception as e:
                log('async err %s' % e)
                if err is not None:
                    self._q.put((lambda _r, f=err, e2=e: f(e2), None))
                    return
                r = None
            self._q.put((done, r))
        threading.Thread(target=work, daemon=True).start()

    def _poll_q(self):
        try:
            while True:
                done, r = self._q.get_nowait()
                try:
                    done(r)
                except Exception as e:
                    log('async done err %s' % e)
        except queue.Empty:
            pass
        self.root.after(40, self._poll_q)

    def new_canvas(self, parent):
        canvas = SW.Canvas(parent, bg=BG, highlightthickness=0)
        vsb = SW.Scrollbar(parent, orient='vertical', command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)
        inner = SW.Frame(canvas, bg=BG)
        wid = canvas.create_window((0, 0), window=inner, anchor='nw')
        inner.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>', lambda e: canvas.itemconfig(wid, width=e.width))
        return canvas, inner

    def wheel(self, ev):
        """全局滚轮：只滚主窗口的卡片列表。

        注意：滚轮是用 bind_all 绑的，事件会从对话框里的控件冒泡上来。
        如果在 Text/Listbox 里（教程、更新日志、体检报告、日志框），交给控件自己滚；
        如果鼠标在子窗口里，也不要滚主窗口背后的列表。
        """
        try:
            w = getattr(ev, 'widget', None)
            if w is not None:
                if isinstance(w, (tk.Text, tk.Listbox)):
                    return
                try:
                    if w.winfo_toplevel() is not self.root:
                        return
                except Exception:
                    pass
            step = int(-ev.delta / 120) if abs(ev.delta) >= 120 else (-1 if ev.delta > 0 else 1)
            cv = self.proj_canvas if self.project == '' else self.canvas
            cv.yview_scroll(step, 'units')
            # 素材页滚到底部时自动加载下一批
            if self.project != '' and getattr(self, '_more_btn', None) is not None and ev.delta < 0:
                try:
                    if cv.yview()[1] > 0.97:
                        self._load_more()
                except Exception:
                    pass
        except Exception:
            pass

    # ---------- 构建 ----------
    def _win_guard(self):
        """窗口被异常 withdraw 时拉回来（用户主动最小化不算）。"""
        try:
            if not self.root.winfo_exists():
                return
            st = self.root.state()
            if st == 'withdrawn':
                log('检测到主窗口被隐藏，自动恢复')
                self.root.deiconify()
                self.root.lift()
        except Exception as e:
            log('win guard err %s' % e)
        try:
            self.root.after(4000, self._win_guard)
        except Exception:
            pass

    def recenter_window(self):
        """把窗口拉回主屏中央（多显示器拔掉后常见）。"""
        try:
            sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            W = min(z(1380), sw - z(50))
            H = min(z(880), sh - z(80))
            self.root.deiconify()
            self.root.geometry('%dx%d+%d+%d' % (W, H, max(0, (sw - W) // 2), max(0, (sh - H) // 2)))
            self.root.lift()
            self.root.focus_force()
            self.set_setting('win_geo', '%dx%d+%d+%d' % (W, H, max(0, (sw - W) // 2),
                                                         max(0, (sh - H) // 2)))
        except Exception as e:
            log('recenter err %s' % e)

    def _geo_debounce(self, e=None):
        """<Configure> 拖窗口时每秒触发几十次，必须防抖后再写库。"""
        try:
            if getattr(self, '_geo_after', None):
                self.root.after_cancel(self._geo_after)
        except Exception:
            pass
        try:
            self._geo_after = self.root.after(800, self._save_geo)
        except Exception:
            self._geo_after = None

    def _save_geo(self, e=None):
        self._geo_after = None
        try:
            if self.root.state() == 'normal':
                self.set_setting('win_geo', self.root.geometry())
        except Exception:
            pass

    def build(self):
        self.root.title('台风素材库  v%s' % VERSION)
        log('dpi s=%.2f screen=%dx%d' % (S(), self.root.winfo_screenwidth(), self.root.winfo_screenheight()))
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = min(z(1380), sw - z(50)), min(z(880), sh - z(80))
        gx, gy = z(20), z(20)
        saved = self.get_setting('win_geo', '')
        m = re.match(r'^(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$', saved or '')
        if m:
            w2, h2, x2, y2 = (int(v) for v in m.groups())
            vx, vy, vw, vh = virtual_screen()
            # 窗口标题栏至少要有一部分落在可视区域里，否则重置
            on_screen = (vw <= 0) or (x2 + w2 > vx + 40 and x2 < vx + vw - 40 and
                                      y2 + 60 > vy and y2 < vy + vh - 40)
            if on_screen and w2 > 400 and h2 > 300:
                W, H, gx, gy = w2, h2, x2, y2
            else:
                log('win_geo 不可见，已重置: %r' % saved)
        self.root.geometry('%dx%d+%d+%d' % (W, H, gx, gy))
        self.root.deiconify()
        self.root.lift()
        self.root.bind('<Configure>', self._geo_debounce)
        self.root.after(4000, self._win_guard)
        self.root.configure(bg=BG)
        try:
            base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
            ico = os.path.join(base, 'taifeng.ico')
            if os.path.exists(ico):
                self.root.iconbitmap(ico)
        except Exception as e:
            log('icon err %s' % e)
        self.root.protocol('WM_DELETE_WINDOW', self.on_close)
        self.root.bind_all('<MouseWheel>', self.wheel)
        self.root.bind_all('<Button-4>', lambda e: self.wheel(type('E', (), {'delta': 120})()))
        self.root.bind_all('<Button-5>', lambda e: self.wheel(type('E', (), {'delta': -120})()))
        try:
            self._install_drop()
        except Exception as e:
            log('drop setup err %s' % e)
        self.root.bind_all('<Control-v>', self.paste_import)
        self.root.bind_all('<Control-V>', self.paste_import)
        self.root.bind_all('<Control-z>', self.undo)
        self.root.bind_all('<Control-Z>', self.undo)

        tight = S() >= 1.4      # 高分屏下收紧，否则 9 个按钮 + 状态条会把「?」挤出屏幕
        top = SW.Frame(self.root, bg=HEAD, height=52)
        top.pack(fill='x'); top.pack_propagate(False)
        SW.Label(top, text='台风素材库', bg=HEAD, fg=FG, font=('Microsoft YaHei', 13, 'bold')).pack(
            side='left', padx=((10, 12) if tight else (16, 18)), pady=(7 if tight else 10))

        def tbtn(text, cmd):
            b = SW.Button(top, text=text, command=cmd, relief='flat', bg=BTN, fg=BTN_FG,
                          activebackground='#30363d', activeforeground='white',
                          font=('Microsoft YaHei', 9),
                          padx=(8 if tight else 12), pady=(4 if tight else 5), bd=0,
                          cursor='hand2')
            b.pack(side='left', padx=3, pady=(7 if tight else 9))
            return b
        self.scan_btn = tbtn('扫描文件夹', self.scan_folder)
        tbtn('添加文件', self.add_files)
        tbtn('拷卡', self.open_card_copy)
        self.import_btn = SW.Button(
            top, text=self._import_btn_text(), command=self.toggle_import_dialog, relief='flat',
            bg=BTN, fg=BTN_FG, activebackground='#30363d', activeforeground='white',
            font=('Microsoft YaHei', 9), padx=(8 if tight else 12), pady=(4 if tight else 5), bd=0,
            cursor='hand2')
        self.import_btn.pack(side='left', padx=3, pady=(7 if tight else 9))
        tbtn('多选', self.toggle_multi)
        if not IS_PORTABLE:
            self.usb_btn = SW.Button(top, text='我的U盘', command=self.open_usb, relief='flat',
                                     bg=BTN, fg=BTN_FG, activebackground='#30363d',
                                     activeforeground='white', font=('Microsoft YaHei', 9),
                                     padx=(8 if tight else 12), pady=(4 if tight else 5), bd=0,
                                     cursor='hand2')
            self.usb_btn.pack(side='left', padx=3, pady=(7 if tight else 9))

        # 低频入口收进菜单，别把搜索框挤出屏幕
        self.tools_btn = tk.Menubutton(top, text='工具 ▾', relief='flat', bg=BTN, fg=BTN_FG,
                                       activebackground='#30363d', activeforeground='white',
                                       font=('Microsoft YaHei', 9), padx=(8 if tight else 12),
                                       pady=(1 if tight else 2), bd=0, cursor='hand2')
        _tm = tk.Menu(self.tools_btn, tearoff=0, bg=HEAD, fg=BTN_FG, activebackground=ACCENT,
                      activeforeground='white', bd=0)
        _tm.add_command(label='新手教程（高亮指路）…', command=self.start_tour)
        _tm.add_command(label='剪辑清单（镜头表 / 机位）…', command=self.open_shots)
        _tm.add_command(label='素材体检…', command=self.open_health)
        _tm.add_command(label='磁盘健康 / 读取扫描…', command=self.open_disk_health)
        _tm.add_command(label='素材库转移（搬到新盘）…', command=self.open_transfer)
        _tm.add_command(label='补记卷序列号…', command=self.backfill_vol)
        _tm.add_command(label='相似图查重…（连拍/重复图片）', command=self.open_dedupe)
        _tm.add_separator()
        _tm.add_command(label='外观…（主题 / 颜色 / 圆角）', command=self.open_appearance)
        _tm.add_separator()
        _tm.add_command(label='重新读取相机信息（评分/型号/颜色）', command=self.refresh_camera_meta)
        _tm.add_command(label='批量重命名…', command=self.open_batch_rename)
        _tm.add_command(label='撤销上次批量重命名', command=self.undo_last_rename)
        _tm.add_separator()
        _tm.add_command(label='把窗口拉回屏幕中央', command=self.recenter_window)
        _tm.add_separator()
        _tm.add_command(label='选片网格（图片批量打标）…', command=self.open_grid)
        _tm.add_command(label='导出素材清单（CSV）…', command=self.export_list)
        _tm.add_command(label='清理音频缓存…', command=self.clear_audio_cache)
        _tm.add_command(label='修复路径…', command=self.open_repair)
        _tm.add_command(label='标签设置…', command=self.open_tag_manager)
        _tm.add_separator()
        _tm.add_command(label='清理失效（不删缺盘）…', command=self.prune)
        self.tools_btn.config(menu=_tm)
        self.tools_btn.pack(side='left', padx=3, pady=(7 if tight else 9))

        self.search = SW.Entry(top, width=(24 if tight else 24), bg=HEAD, fg=FG, insertbackground=FG, relief='flat', highlightthickness=1, highlightbackground=LINE,
                               font=('Microsoft YaHei', 10))
        SW.Button(top, text='?', command=self.open_about, relief='flat', bg=BTN, fg=DIM,
                  activebackground='#30363d', activeforeground='white', font=('Microsoft YaHei', 9, 'bold'),
                  padx=8, pady=3, bd=0, cursor='hand2').pack(side='right', padx=(4, 2),
                                                                pady=(7 if tight else 9))
        self.search.pack(side='right', padx=(0, 6), pady=9, ipady=4)
        self.chip = SW.Label(top, text='', bg=PANEL, fg=DIM, font=('Microsoft YaHei', 8),
                             padx=(6 if S() >= 1.4 else 10), pady=4, bd=0, cursor='hand2')
        self.chip.bind('<Button-1>', lambda e: self.open_health(self.health))
        self.vol_chip = SW.Label(top, text='', bg=PANEL, fg=ACCENT,
                                 font=('Microsoft YaHei', 8), padx=8, pady=4, bd=0, cursor='hand2')
        self.vol_chip.bind('<Button-1>', lambda e: self.backfill_vol())
        self.chip.bind('<Enter>', lambda e: self.chip.config(bg=BTN))
        self.chip.bind('<Leave>', lambda e: self.chip.config(bg=self._chip_bg))
        self.disk_chip = SW.Label(top, text='', bg='#2a2113', fg='#f0b429',
                                  font=('Microsoft YaHei', 8), padx=8, pady=4, bd=0, cursor='hand2')
        self.disk_chip.bind('<Button-1>', lambda e: self.open_disk_health())
        self.search.bind('<KeyRelease>', lambda e: self.on_search())
        # 占位提示 + 一键清空
        self._search_ph = '搜索 文件名 / 标签 / 备注'
        self._ph_on = True
        self.search.insert(0, self._search_ph)
        self.search.config(fg=DIM)

        def _s_in(e=None):
            if self._ph_on:
                self.search.delete(0, 'end')
                self.search.config(fg=FG)
                self._ph_on = False

        def _s_out(e=None):
            if not self.search.get().strip():
                self.search.insert(0, self._search_ph)
                self.search.config(fg=DIM)
                self._ph_on = True
        self.search.bind('<FocusIn>', _s_in)
        self.search.bind('<FocusOut>', _s_out)
        self.search.bind('<Escape>', lambda e: (self.clear_search(), 'break')[1])
        self.btn_clear = SW.Button(top, text='清空', command=self.clear_search, relief='flat',
                                   bg=BTN, fg=DIM, activebackground='#30363d',
                                   font=('Microsoft YaHei', 8), padx=8, pady=2, bd=0, cursor='hand2')
        self.btn_clear.pack(side='right', padx=(0, 2), pady=(7 if tight else 9))

        # 项目页
        self.proj_page = SW.Frame(self.root, bg=BG)
        phead = SW.Frame(self.proj_page, bg=BG, height=40)
        phead.pack(fill='x'); phead.pack_propagate(False)
        SW.Label(phead, text='项目', bg=BG, fg=FG, font=('Microsoft YaHei', 11, 'bold')).pack(side='left', padx=16, pady=8)
        self.proj_count = SW.Label(phead, text='', bg=BG, fg=DIM, font=('Microsoft YaHei', 9))
        self.proj_count.pack(side='right', padx=16)

        vrow = SW.Frame(self.proj_page, bg=BG)
        vrow.pack(fill='x')
        SW.Label(vrow, text='视图', bg=BG, fg=DIM, font=('Microsoft YaHei', 9)).pack(
            side='left', padx=(16, 6), pady=4)
        self.proj_view_chips = {}
        for key, label in (('active', '进行中'), ('past', '往期'), ('all', '全部')):
            c = SW.Label(vrow, text=label, bg=BTN, fg=BTN_FG, font=('Microsoft YaHei', 9),
                         padx=10, pady=2, cursor='hand2')
            c.pack(side='left', padx=4, pady=4)
            c.bind('<Button-1>', lambda e, k=key: self.set_proj_view(k))
            self.proj_view_chips[key] = c
        self.set_proj_view('active', refresh=False)
        pw = SW.Frame(self.proj_page, bg=BG)
        pw.pack(fill='both', expand=True)
        self.proj_canvas, self.proj_inner = self.new_canvas(pw)
        self.proj_canvas.bind('<Configure>', self.on_proj_resize, add='+')

        # 素材页
        self.list_page = SW.Frame(self.root, bg=BG)
        head = SW.Frame(self.list_page, bg=BG, height=44)
        head.pack(fill='x'); head.pack_propagate(False)
        SW.Button(head, text='←  项目', command=self.show_projects, relief='flat', bg=BTN, fg=BTN_FG,
                  font=('Microsoft YaHei', 9), padx=10, pady=3, bd=0, cursor='hand2').pack(side='left', padx=14, pady=9)
        self.proj_title = SW.Label(head, text='', bg=BG, fg=FG, font=('Microsoft YaHei', 11, 'bold'))
        self.proj_title.pack(side='left', padx=6)
        self.count_lbl = SW.Label(head, text='', bg=BG, fg=DIM, font=('Microsoft YaHei', 9))
        self.count_lbl.pack(side='right', padx=(10, 16))
        SW.Button(head, text='批量打标', command=self.open_batch_tag_preview, relief='flat', bg='#238636',
                  fg='white', font=('Microsoft YaHei', 9), padx=12, pady=3, bd=0,
                  cursor='hand2').pack(side='right', pady=9)
        self.sort_btn = tk.Menubutton(head, text='排序 ▾', relief='flat', bg=BTN, fg=BTN_FG,
                                      activebackground='#30363d', activeforeground='white',
                                      font=('Microsoft YaHei', 9), padx=10, bd=0, cursor='hand2')
        _sm = tk.Menu(self.sort_btn, tearoff=0, bg=HEAD, fg=BTN_FG, activebackground=ACCENT,
                      activeforeground='white', bd=0)
        for _k, _l in (('manual', '手动顺序（可拖动卡片调整）'), ('default', '分组 + 名称'),
                       ('rating', '评分 高→低'), ('added', '添加时间 新→旧'),
                       ('mtime', '最近更新（拍摄/修改时间）'),
                       ('dur', '时长 长→短'), ('size', '文件 大→小'), ('name', '名称')):
            _sm.add_command(label=_l, command=lambda k=_k: self.set_sort(k))
        self.sort_btn.config(menu=_sm)
        self.sort_btn.pack(side='right', padx=(0, 6), pady=9)
        SW.Button(head, text='标签检索', command=self.open_tag_search, relief='flat',
                  bg=BTN, fg=BTN_FG, font=('Microsoft YaHei', 9), padx=10, pady=3,
                  bd=0, cursor='hand2').pack(side='right', padx=(0, 6), pady=9)
        self.scope_btn = SW.Button(head, text='搜索：本项', command=self.toggle_search_scope,
                                   relief='flat', bg=BTN, fg=BTN_FG,
                                   font=('Microsoft YaHei', 9), padx=10, pady=3, bd=0,
                                   cursor='hand2')
        self.scope_btn.pack(side='right', padx=(0, 6), pady=9)

        bar = SW.Frame(self.list_page, bg=BG, height=40)
        bar.pack(fill='x'); bar.pack_propagate(False)
        SW.Label(bar, text='类型', bg=BG, fg=DIM, font=('Microsoft YaHei', 9)).pack(side='left', padx=(16, 6))
        self.kind_chips = {}
        for key, label in (('', '全部'), ('video', '视频'), ('image', '图片')):
            c = SW.Label(bar, text=label, bg=BTN, fg=BTN_FG, font=('Microsoft YaHei', 9),
                         padx=10, pady=2, cursor='hand2')
            c.pack(side='left', padx=4, pady=7)
            c.bind('<Button-1>', lambda e, k=key: self.set_kind(k))
            self.kind_chips[key] = c
        self.set_kind('', refresh=False)
        SW.Label(bar, text='  ', bg=BG).pack(side='left')
        SW.Label(bar, text='分辨率', bg=BG, fg=DIM, font=('Microsoft YaHei', 9)).pack(side='left', padx=(8, 6))
        self.res_chips = {}
        for label in ('4K', '2.7K', '1080P', ''):
            c = SW.Label(bar, text=label or '全部', bg=BTN, fg=BTN_FG, font=('Microsoft YaHei', 9),
                         padx=10, pady=2, cursor='hand2')
            c.pack(side='left', padx=4, pady=7)
            c.bind('<Button-1>', lambda e, l=label: self.set_res(l))
            self.res_chips[label] = c
        self.set_res('', refresh=False)

        rbar = SW.Frame(self.list_page, bg=BG, height=38)
        rbar.pack(fill='x'); rbar.pack_propagate(False)
        SW.Label(rbar, text='评分', bg=BG, fg=DIM, font=('Microsoft YaHei', 9)).pack(side='left', padx=(16, 6))
        self.rating_chips = {}
        for key, label in (('', '全部'), ('pos', '已评分'),
                           ('1', '1★'), ('2', '2★'), ('3', '3★'), ('4', '4★'), ('5', '5★'),
                           ('ge4', '4★以上'), ('zero', '未评分')):
            c = SW.Label(rbar, text=label, bg=BTN, fg=BTN_FG, font=('Microsoft YaHei', 9),
                         padx=10, pady=2, cursor='hand2')
            c.pack(side='left', padx=4, pady=6)
            c.bind('<Button-1>', lambda e, k=key: self.set_rating_filter(k))
            self.rating_chips[key] = c
        self.set_rating_filter('', refresh=False)
        self._set_menu = tk.Menu(self.root, tearoff=0, bg=HEAD, fg=FG,
                                 activebackground=ACCENT, activeforeground='white', bd=0)
        set_btn = SW.Label(rbar, text='集合 ▾', bg=BTN, fg=BTN_FG,
                           font=('Microsoft YaHei', 9), padx=8, pady=2, cursor='hand2')
        set_btn.pack(side='left', padx=(14, 4), pady=6)
        set_btn.bind('<Button-1>', lambda e: (self._refresh_set_menu(),
                                              self._set_menu.tk_popup(e.x_root, e.y_root)))
        SW.Label(rbar, text='（把常用筛选存下来）', bg=BG, fg=DIM,
                 font=('Microsoft YaHei', 7)).pack(side='left')

        # 机型 / 色彩两行：值来自库里，动态生成；没数据就把高度收成 0，不占地方
        self.meta_host = SW.Frame(self.list_page, bg=BG)
        self.meta_host.pack(fill='x')
        self.cam_bar = SW.Frame(self.meta_host, bg=BG, height=0)
        self.cs_bar = SW.Frame(self.meta_host, bg=BG, height=0)
        self.cam_chips = {}
        self.cs_chips = {}
        self.cam_bar.pack(fill='x'); self.cam_bar.pack_propagate(False)
        self.cs_bar.pack(fill='x'); self.cs_bar.pack_propagate(False)

        self.selbar = SW.Frame(self.list_page, bg=HEAD, height=44)
        self.sel_lbl = SW.Label(self.selbar, text='', bg=HEAD, fg=FG, font=('Microsoft YaHei', 9))
        self.sel_lbl.pack(side='left', padx=14)
        def sbtn(text, cmd, color=BTN):
            SW.Button(self.selbar, text=text, command=cmd, relief='flat', bg=color, fg=BTN_FG,
                      font=('Microsoft YaHei', 9), padx=10, pady=3, bd=0, cursor='hand2').pack(side='left', padx=4)
        sbtn('批量改标签', self.batch_edit, '#238636')
        sbtn('批量设为项目封面', self.batch_cover)
        sbtn('取消选择', self.clear_selection)
        self.selbar.pack_forget()

        self.tagbar = SW.Frame(self.list_page, bg=BG)
        self.tagbar.pack(fill='x')

        lw = SW.Frame(self.list_page, bg=BG)
        lw.pack(fill='both', expand=True)
        self.canvas, self.inner = self.new_canvas(lw)
        self.canvas.bind('<Configure>', self.on_item_resize, add='+')
        self.hint_lbl = SW.Label(self.list_page,
                                 text='1–5 打分 · 0 清除 · P 精选 · X 废片 · Enter 打开 · ←→ 移动 · F1 教程',
                                 bg=BG, fg=DIM, font=('Microsoft YaHei', 8), anchor='w')
        self.hint_lbl.pack(side='bottom', fill='x', padx=16, pady=(2, 6))

        # 详情页
        self.detail_page = SW.Frame(self.root, bg=BG)
        dh = SW.Frame(self.detail_page, bg=BG, height=44)
        dh.pack(fill='x'); dh.pack_propagate(False)
        SW.Button(dh, text='←  返回', command=self.show_items, relief='flat', bg=BTN, fg=BTN_FG,
                  font=('Microsoft YaHei', 9), padx=10, pady=3, bd=0, cursor='hand2').pack(side='left', padx=14, pady=9)
        self.d_title = SW.Label(dh, text='', bg=BG, fg=FG, font=('Microsoft YaHei', 11, 'bold'))
        self.d_title.pack(side='left', padx=6)

        self._build_timeline()

        dbody = SW.Frame(self.detail_page, bg=BG)
        dbody.pack(fill='both', expand=True, padx=14, pady=(0, 8))
        self.d_preview = SW.Label(dbody, bg='#000', text='', fg=DIM)
        self.d_preview.pack(side='left', fill='both', expand=True)
        # 双击预览画面 = 进入/退出播放（比去找右下角按钮顺手）
        self.d_preview.bind('<Double-Button-1>', self._dbl_play)
        self.d_preview.configure(cursor='hand2')
        side = SW.Frame(dbody, bg=PANEL, width=250)
        side.pack(side='left', fill='y', padx=(12, 0))
        side.pack_propagate(False)
        SW.Label(side, text='参数', bg=PANEL, fg=DIM, font=('Microsoft YaHei', 9), anchor='w').pack(fill='x', padx=12, pady=(10, 4))
        self.d_info = SW.Label(side, text='', bg=PANEL, fg=BTN_FG, justify='left', anchor='nw',
                               font=('Microsoft YaHei', 9), wraplength=222)
        self.d_info.pack(fill='x', padx=12)
        self.btn_sound = SW.Button(side, text='', command=self.toggle_sound, relief='flat',
                                   bg=BTN, fg=BTN_FG, font=('Microsoft YaHei', 9),
                                   pady=4, bd=0, cursor='hand2')
        self.btn_sound.pack(fill='x', padx=12, pady=(2, 2))
        self._update_sound_btn()

        nav = SW.Frame(side, bg=PANEL)
        nav.pack(fill='x', padx=12, pady=(2, 4))
        SW.Button(nav, text='↑ 上一条', command=self.prev_item, relief='flat', bg=BTN,
                  fg=BTN_FG, font=('Microsoft YaHei', 9), pady=3, bd=0,
                  cursor='hand2').pack(side='left', fill='x', expand=True, padx=(0, 3))
        SW.Button(nav, text='↓ 下一条', command=self.next_item, relief='flat', bg=BTN,
                  fg=BTN_FG, font=('Microsoft YaHei', 9), pady=3, bd=0,
                  cursor='hand2').pack(side='left', fill='x', expand=True, padx=(3, 0))
        for text, cmd in (('▶  播放', self.open_file), ('复制路径', self.copy_path),
                          ('打开所在文件夹', self.reveal), ('重命名', self.rename), ('移除', self.remove)):
            SW.Button(side, text=text, command=cmd, relief='flat', bg=BTN, fg=BTN_FG,
                      font=('Microsoft YaHei', 9), pady=4, bd=0, cursor='hand2').pack(fill='x', padx=12, pady=3)

    # ---------- 详情页 · 可拖动时间轴 ----------
    def _build_timeline(self):
        self.tl = SW.Frame(self.detail_page, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        self.tl.pack(side='bottom', fill='x', padx=14, pady=(0, 10))
        # 注意：时间轴先 pack 到 bottom，预览区才能吃掉剩余高度（pack 顺序决定布局）

        head = SW.Frame(self.tl, bg=PANEL)
        head.pack(fill='x', padx=12, pady=(8, 2))
        SW.Label(head, text='时间轴', bg=PANEL, fg=FG, font=('Microsoft YaHei', 10, 'bold')).pack(side='left')
        SW.Label(head, text='拖动换帧 · ←/→ 逐帧 · Shift+←/→ 5 秒 · Home/End 首尾',
                 bg=PANEL, fg=DIM, font=('Microsoft YaHei', 8)).pack(side='left', padx=12)
        self.tl_status = SW.Label(head, text='', bg=PANEL, fg=ACCENT, font=('Microsoft YaHei', 8))
        self.tl_status.pack(side='right')
        self.d_fixbtn = SW.Button(head, text='修复路径…', command=self.open_repair, relief='flat',
                                  bg='#3d2b12', fg='#f0b429', font=('Microsoft YaHei', 8),
                                  padx=8, pady=1, bd=0, cursor='hand2')

        self.tl_canvas = SW.Canvas(self.tl, height=146, bg=PANEL, highlightthickness=0, cursor='hand2')
        self.tl_canvas.pack(fill='x', padx=12)
        self.tl_canvas.bind('<Button-1>', self._tl_press)
        self.tl_canvas.bind('<B1-Motion>', self._tl_move)
        self.tl_canvas.bind('<ButtonRelease-1>', self._tl_release)
        self.tl_canvas.bind('<Configure>', lambda e: self._tl_redraw())

        bar = SW.Frame(self.tl, bg=PANEL)
        bar.pack(fill='x', padx=12, pady=(2, 8))
        self.btn_play = SW.Button(bar, text='▶ 预览播放', command=self.toggle_play, relief='flat',
                                  bg='#238636', fg='white', font=('Microsoft YaHei', 9),
                                  padx=12, pady=3, bd=0, cursor='hand2')
        self.btn_play.pack(side='left', padx=(0, 8))
        for text, cmd in (('首帧', lambda: self._jump(0.0)),
                          ('上一帧', lambda: self._step(-1)),
                          ('下一帧', lambda: self._step(1)),
                          ('末帧', lambda: self._jump(-1.0))):
            SW.Button(bar, text=text, command=cmd, relief='flat', bg=BTN, fg=BTN_FG,
                      font=('Microsoft YaHei', 9), padx=10, pady=3, bd=0,
                      cursor='hand2').pack(side='left', padx=(0, 6))
        self.tc_lbl = SW.Label(bar, text='--:--.--', bg=PANEL, fg=FG, font=('Consolas', 12))
        self.tc_lbl.pack(side='left', padx=(10, 0))
        self.tc_total = SW.Label(bar, text='/ --:--.--', bg=PANEL, fg=DIM, font=('Consolas', 10))
        self.tc_total.pack(side='left', padx=(6, 0))
        self.frame_lbl = SW.Label(bar, text='', bg=PANEL, fg=ACCENT, font=('Microsoft YaHei', 9))
        self.frame_lbl.pack(side='left', padx=14)
        SW.Label(bar, text='看过的帧会缓存，回拖不用等', bg=PANEL, fg=DIM,
                 font=('Microsoft YaHei', 8)).pack(side='right')

        self.root.bind('<Left>', lambda e: self._on_arrow(e, -1, 0))
        self.root.bind('<Right>', lambda e: self._on_arrow(e, 1, 0))
        self.root.bind('<Up>', lambda e: self._on_arrow(e, 0, -1))
        self.root.bind('<Down>', lambda e: self._on_arrow(e, 0, 1))
        self.root.bind('<Home>', lambda e: self._key_jump(e, 0))
        self.root.bind('<End>', lambda e: self._key_jump(e, 1))
        for _k in '12345':
            self.root.bind('<Key-%s>' % _k, lambda e, n=int(_k): self._key_rate(e, n))
        self.root.bind('<Key-0>', lambda e: self._key_rate(e, 0))
        for _k in ('p', 'P'):
            self.root.bind('<Key-%s>' % _k, lambda e: self._key_status(e, '精选'))
        for _k in ('x', 'X'):
            self.root.bind('<Key-%s>' % _k, lambda e: self._key_status(e, '废片'))
        self.root.bind('<Return>', self._key_open)
        self.root.bind('<Escape>', self._key_escape)
        self.root.bind('<Prior>', lambda e: (self.prev_item(), 'break')[-1])
        self.root.bind('<Next>', lambda e: (self.next_item(), 'break')[-1])
        self.root.bind('<F1>', lambda e: self.open_help())
        self.root.bind('<space>', self._key_space)

        self._strip_path = ''
        self._strip_tried = False
        self._strip_photo = None
        self._strip_pil = None

    def _tl_geometry(self):
        w = max(1, self.tl_canvas.winfo_width())
        return w

    def _tl_redraw(self):
        """重画胶片条 + 进度 + 播放头 + 刻度。"""
        cv = self.tl_canvas
        cv.delete('all')
        w = self._tl_geometry()
        SH = z(96)
        dur = self.d_dur or 0.0
        if self._strip_pil is not None and w > z(40):
            try:
                im = self._strip_pil.resize((w, SH))
                self._strip_photo = ImageTk.PhotoImage(im)
                cv.create_image(0, 0, image=self._strip_photo, anchor='nw')
            except Exception as e:
                log('strip draw err %s' % e)
                cv.create_rectangle(0, 0, w, SH, fill='#0a0f14', outline='')
        else:
            cv.create_rectangle(0, 0, w, SH, fill='#0a0f14', outline='')
            if self.d_path and is_offline(self.d_path):
                tip = '磁盘未连接，无法生成时间轴'
            elif self.d_path and getattr(self, '_strip_tried', False):
                tip = '（时间轴不可用）'
            else:
                if not self.d_path:
                    tip = ''
                elif getattr(self, '_strip_elapsed', 0) >= 1:
                    tip = '时间轴生成中… 已等 %d 秒（首次较慢）' % int(self._strip_elapsed)
                else:
                    tip = '时间轴生成中…'
            cv.create_text(w // 2, SH // 2, text=tip, fill='#8b949e', font=('Microsoft YaHei', 9))
        # 进度条
        cv.create_rectangle(0, SH + z(12), w, SH + z(18), fill=BTN, outline='')
        frac = (self.d_time / dur) if dur else 0.0
        frac = max(0.0, min(1.0, frac))
        x = int(frac * w)
        if x > 0:
            cv.create_rectangle(0, SH + z(12), x, SH + z(18), fill=ACCENT, outline='')
        # 刻度（5 段，整秒标签，避免长片上标签互相压住）
        for i in range(6):
            tx = int(w * i / 5.0)
            cv.create_line(tx, SH + z(22), tx, SH + z(26), fill='#30363d')
            sec = int(round(dur * i / 5.0))
            lab = '%d:%02d' % (sec // 60, sec % 60)
            anchor = 'nw' if i == 0 else ('ne' if i == 5 else 'n')
            tx2 = 0 if i == 0 else (w if i == 5 else tx)
            cv.create_text(tx2, SH + z(31), text=lab, fill='#8b949e',
                           font=('Microsoft YaHei', 7), anchor=anchor)
        # 播放头
        cv.create_line(x, 0, x, SH, fill=ACCENT, width=z(2))
        cv.create_polygon(x - z(6), 0, x + z(6), 0, x, z(8), fill=ACCENT, outline='')
        cv.create_oval(x - z(6), SH + z(9), x + z(6), SH + z(21), fill=FG, outline='')

    # ---------- 预览播放 ----------
    def _play_fps_for(self, res):
        try:
            w = int(str(res).split('x')[0])
        except Exception:
            w = 1920
        if w >= 3000:
            return 8           # 实测这条链路（硬解+缩放+MJPEG）约 10 帧/秒，取 8 保证实时
        if w >= 2500:
            return 12
        if w >= 1800:
            return 20
        return 25

    def toggle_play(self):
        if self.d_playing:
            self.stop_play()
        else:
            self.start_play(self.d_time)

    def _dbl_play(self, _e=None):
        """双击预览画面：视频就进播放，图片给个提示。"""
        if not self.d_path or is_offline(self.d_path):
            return 'break'
        if not (self.d_dur or 0) >= 1:
            messagebox.showinfo('预览播放', '这条是图片，没有播放。')
            return 'break'
        self.toggle_play()
        return 'break'

    def start_play(self, t=None):
        if not self.d_path or is_offline(self.d_path):
            return
        self.stop_play()
        t = max(0.0, min(self.d_dur or 0.0, self.d_time if t is None else t))
        if not FF:
            messagebox.showinfo('预览播放', '没找到 ffmpeg，无法播放')
            return
        row_res = self.cur[8] if self.cur and len(self.cur) > 8 else ''
        self._play_fps = self._play_fps_for(row_res)
        self._play_start = t
        self._play_t0 = time.time()
        self._play_frames = 0
        self._play_gen += 1
        gen = self._play_gen
        self._seek['gen'] += 1          # 作废在途取帧
        self._play_q = queue.Queue(maxsize=4)
        src = self.d_path
        args = [FF, '-nostdin', '-hide_banner', '-loglevel', 'error',
                '-hwaccel', 'd3d11va',
                '-ss', '%.3f' % t, '-i', src,
                '-an', '-vf', 'fps=%d,scale=%d:-2' % (self._play_fps, z(900)),
                '-q:v', '5', '-f', 'image2pipe', '-vcodec', 'mjpeg', '-']
        try:
            p = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL,
                                 creationflags=CREATE_NO_WINDOW if os.name == 'nt' else 0,
                                 bufsize=1 << 20)
        except Exception as e:
            log('play spawn err %s' % e)
            return
        self._player = p
        CHILDREN.add(p)
        self.d_playing = True
        self.btn_play.config(text='⏸ 暂停', bg='#9e6a03')
        self.tl_status.config(text='播放中 %d fps' % self._play_fps)
        if self.audio_on:
            self._start_audio(t)

        def reader():
            buf = b''
            try:
                while True:
                    chunk = p.stdout.read(65536)
                    if not chunk:
                        break
                    buf += chunk
                    while True:
                        i = buf.find(b'\xff\xd8')
                        if i < 0:
                            buf = buf[-2:]
                            break
                        j = buf.find(b'\xff\xd9', i + 2)
                        if j < 0:
                            break
                        frame = buf[i:j + 2]
                        buf = buf[j + 2:]
                        try:
                            self._play_q.put_nowait(frame)
                        except queue.Full:
                            try:
                                self._play_q.get_nowait()
                            except Exception:
                                pass
                            try:
                                self._play_q.put_nowait(frame)
                            except Exception:
                                pass
            except Exception as e:
                log('play reader err %s' % e)
            finally:
                try:
                    p.stdout.close()
                except Exception:
                    pass
        threading.Thread(target=reader, daemon=True).start()
        self._pump(gen)

    def _pump(self, gen):
        if not self.d_playing or gen != self._play_gen:
            return
        frame = None
        try:
            while True:
                frame = self._play_q.get_nowait()
        except queue.Empty:
            pass
        if frame is not None:
            try:
                from io import BytesIO
                im = Image.open(BytesIO(frame)).convert('RGB')
                maxw, maxh = self._preview_box()
                im.thumbnail((maxw, maxh))
                self._dp = ImageTk.PhotoImage(im)
                self.d_preview.config(image=self._dp, text='')
                self._play_frames += 1
            except Exception as e:
                log('play frame err %s' % e)
        # 按真实时间推进（宁可丢帧也保持实时，方便判断运镜）
        t = self._play_start + (time.time() - self._play_t0)
        if self.d_dur and t >= self.d_dur:
            self.d_time = self.d_dur
            self._update_clock()
            self._tl_redraw()
            self.stop_play()
            return
        self.d_time = t
        # 音频是分段窗口：快播到窗口末尾就提前抽下一段，避免越过边界后静默
        try:
            if self.audio_on and self.d_playing and self._audio_win:
                w_end = self._audio_win[1]
                if w_end and t >= w_end - 2 and (not self.d_dur or t < self.d_dur - 1):
                    self._start_audio(t)
        except Exception:
            pass
        self._update_clock()
        self._tl_redraw()
        self._play_after = self.root.after(50, lambda: self._pump(gen))

    def stop_play(self, quiet=False):
        self._play_gen += 1
        self.d_playing = False
        try:
            self.audio.close()      # 只 stop 会让旧 WAV 一直被占用，删缓存时删不掉
        except Exception:
            pass
        self._audio_win = (0.0, 0.0)
        if self._play_after:
            try:
                self.root.after_cancel(self._play_after)
            except Exception:
                pass
            self._play_after = None
        p = self._player
        self._player = None
        if p is not None:
            try:
                p.kill()
                p.wait(timeout=1)
            except Exception:
                pass
            try:
                CHILDREN.discard(p)
            except Exception:
                pass
        try:
            self.btn_play.config(text='▶ 预览播放', bg='#238636')
        except Exception:
            pass
        if not quiet:
            try:
                self.tl_status.config(text='')
            except Exception:
                pass

    def _tl_tick(self, t0):
        """生成时间轴时每秒刷新一次「已等 N 秒」，避免看起来像卡死。"""
        def tick():
            if self._strip_pil is not None or getattr(self, '_strip_tried', False):
                return
            if getattr(self, '_strip_t0', None) != t0:
                return
            self._strip_elapsed = time.time() - t0
            try:
                self._tl_redraw()
            except Exception:
                return
            self.root.after(500, tick)
        self.root.after(500, tick)

    def _tl_strip_done(self, gen, st):
        self._strip_tried = True
        if gen != self._seek['gen']:
            return
        self._strip_path = st or ''
        if st:
            try:
                self._strip_pil = Image.open(st).convert('RGB')
            except Exception as e:
                log('strip load err %s' % e)
                self._strip_pil = None
        else:
            self._strip_pil = None
        self._tl_redraw()

    def _tl_load_strip(self):
        self._strip_pil = None
        self._strip_photo = None
        self._strip_tried = False
        self._strip_t0 = time.time()
        self._strip_elapsed = 0.0
        self._tl_redraw()
        self._tl_tick(time.time())
        if not self.d_path:
            return
        gen = self._seek['gen']
        path, dur = self.d_path, self.d_dur
        if dur and dur > 1800:
            return

        def build():
            # 数据库里的时长可能是旧的/被改过的，取实际探测值兜底，避免抽帧超出片尾
            try:
                real = probe(path)[0] or 0
            except Exception:
                real = 0
            use = min(dur, real) if (dur and real) else (dur or real or 30)
            return filmstrip(path, use, n=6, wid=z(300), h=z(96))
        self.async_do(build, lambda st: self._tl_strip_done(gen, st))

    def _tl_x_to_time(self, x):
        w = self._tl_geometry()
        return max(0.0, min(1.0, x / float(w))) * (self.d_dur or 0.0)

    def _tl_press(self, ev):
        if not self.d_path or not self.d_dur:
            return
        if self.d_playing:
            self.stop_play()
        self._tl_drag = True
        self._tl_seek_at(ev.x, precise=False, immediate=True)

    def _tl_move(self, ev):
        if not self._tl_drag:
            return
        self._tl_seek_at(ev.x, precise=False, immediate=False)

    def _tl_release(self, ev):
        if not self._tl_drag:
            return
        self._tl_drag = False
        if self._tl_after:
            try:
                self.tl_canvas.after_cancel(self._tl_after)
            except Exception:
                pass
            self._tl_after = None
        self._tl_seek_at(ev.x, precise=True, immediate=True)

    def _tl_seek_at(self, x, precise, immediate):
        t = self._tl_x_to_time(x)
        if immediate:
            self._seek_to(t, precise=precise)
            return
        self.d_time = t
        self._update_clock()
        self._tl_redraw()
        if self._tl_after:
            try:
                self.tl_canvas.after_cancel(self._tl_after)
            except Exception:
                pass
        self._tl_after = self.tl_canvas.after(70, lambda: self._seek_to(t, precise=False))

    def on_proj_resize(self, ev):
        cols = max(1, (ev.width - z(20)) // (z(CARD_W) + z(20)))
        if cols != self.pcols:
            self.pcols = cols
            if self.project == '':
                self.root.after_idle(self.render_projects)

    def on_item_resize(self, ev):
        cols = max(1, (ev.width - z(20)) // (z(CARD_W) + z(20)))
        if cols != self.cols:
            self.cols = cols
            if self.project:
                self.root.after_idle(self.render_items)

    # ---------- 页面切换 ----------
    def hide_all(self):
        self.stop_play(quiet=True)
        self._seek['gen'] += 1        # 作废在途取帧，避免旧素材的帧贴到新页面
        self._seek['pending'] = None
        self.page = ''
        for p in (self.proj_page, self.list_page, self.detail_page):
            p.pack_forget()

    def show_projects(self):
        self.project = ''
        self.hide_all()
        self.page = 'projects'
        self.proj_page.pack(fill='both', expand=True)
        self.render_projects()

    def show_items(self, project=None):
        changed = (project is not None and project != self.project)
        if project is not None:
            self.project = project
        if not self.project:
            self.show_projects()
            return
        if changed:
            self.tag_filter = {}      # 只有换项目才清筛选；从详情返回时保留
        self.tag_groups = self.load_tag_groups()
        self.hide_all()
        self.page = 'items'
        self.list_page.pack(fill='both', expand=True)
        self.proj_title.config(text=self.project)
        self.render_tagbar()
        self.load_items()

    def open_detail(self, row):
        try:
            self._return_scroll = self.canvas.yview()[0]
            self._return_id = row[0]
        except Exception:
            self._return_scroll = None
        self.cur = row
        (iid, path, name, proj, grp, tags, note, dur, res, fps, codec,
         size, mtime, added, rating) = tuple(row)[:15]
        self.hide_all()
        self.page = 'detail'
        self.detail_page.pack(fill='both', expand=True)
        self.d_title.config(text=name)
        self.d_preview.config(image='', text='载入中…')

        # —— 播放器状态：换素材时 gen+1，旧请求回来直接丢弃，避免串帧 ——
        self._seek['gen'] += 1
        self._seek['pending'] = None
        self.d_path = path
        try:
            self.d_fps = float(fps)
        except Exception:
            self.d_fps = 0.0
        self.d_dur = float(dur or 0)
        self.d_total = int(round(self.d_dur * self.d_fps)) if self.d_fps else 0
        self.d_frame = 0
        self.d_time = 0.0

        off = is_offline(path)
        stars = ('★' * (rating or 0) + '☆' * (5 - (rating or 0))) if rating else '未评分'
        try:
            _cam = self.con.execute(
                'SELECT COALESCE(camera,""), COALESCE(cam_rating,0), COALESCE(cam_label,"") '
                'FROM items WHERE id=?', (row[0],)).fetchone() or ('', 0, '')
        except Exception:
            _cam = ('', 0, '')
        _camline = ''
        if _cam[0]:
            _camline = '\n相机　　%s' % _cam[0]
        if _cam[1]:
            _camline += '\n机内评分 %s' % ('★' * int(_cam[1]))
        if _cam[2]:
            _camline += '\n颜色标签 %s' % _cam[2]
        _cs = color_of(tags)
        if _cs:
            _camline += '\n色彩　　%s' % _cs
        self.d_info.config(text=(f'分辨率　{res or "—"}\n时长　　{dur or "—"} 秒\n帧率　　{fps or "—"} fps\n'
                                 f'编码　　{codec or "—"}\n大小　　{round((size or 0) / 1048576, 1)} MB\n'
                                 f'项目　　{proj or "—"}\n分组　　{grp or "—"}\n标签　　{tags or "—"}\n'
                                 f'评分　　{stars}' + _camline + f'\n\n{path}'))
        self.tc_total.config(text='/ ' + fmt_time(self.d_dur))
        self._update_clock()
        self.tl_status.config(text='')

        # 缺盘：不假装「无法预览」，直接说清楚，并给出修复入口
        if off:
            self.d_preview.config(image='',
                                  text='%s 未连接\n\n素材记录还在，插上磁盘就能恢复预览。\n'
                                       '也可以点右上角「修复路径」把它指向新位置。' % drive_of(path))
            self.tl_status.config(text='%s 未连接' % drive_of(path))
            self._strip_pil = None
            self._tl_redraw()
            self.d_fixbtn.pack(side='right', padx=(0, 8))
            return
        self.d_fixbtn.pack_forget()

        self._tl_load_strip()
        gen0 = self._seek['gen']

        def small_done(st):
            if gen0 != self._seek['gen'] or self.page != 'detail' or not st:
                return
            try:
                im = Image.open(st).convert('RGB')
                maxw, maxh = self._preview_box()
                im.thumbnail((maxw, maxh))
                self._dp = ImageTk.PhotoImage(im)
                self.d_preview.config(image=self._dp, text='')
            except Exception as e:
                log('detail thumb err %s' % e)
        self.async_do(lambda: thumb(path, wid=z(700)), small_done)
        self._seek_to(0.0, precise=True)
        try:
            self.d_preview.focus_set()
        except Exception:
            pass

    # ---------- 取帧引擎 ----------
    def _update_clock(self):
        t = self.d_time
        self.tc_lbl.config(text=fmt_time(t))
        if self.d_total:
            f = min(self.d_total - 1, int(round(t * self.d_fps)))
            self.frame_lbl.config(text='帧 %d / %d' % (f, self.d_total))
        elif self.d_fps:
            self.frame_lbl.config(text='帧 ~%d' % int(round(t * self.d_fps)))
        else:
            self.frame_lbl.config(text='')

    def _fcache_get(self, key):
        b = self._fcache.get(key)
        if b is not None:
            self._fcache.move_to_end(key)
        return b

    def _fcache_put(self, key, data):
        self._fcache[key] = data
        self._fcache.move_to_end(key)
        while len(self._fcache) > 120:
            self._fcache.popitem(last=False)

    def _seek_to(self, t, precise=False):
        if not self.d_path:
            return
        t = max(0.0, min(self.d_dur or 0.0, float(t)))
        self.d_time = t
        self._update_clock()
        self._tl_redraw()
        if self.d_playing and self.audio_on:
            self._start_audio(t)        # 拖动后重新对齐声音
        wid = z(1000)                   # 拖动和高清同尺寸，松手时画面不会跳一下
        key = (self.d_path, int(t * 1000))
        self._seek['seq'] += 1
        seq = self._seek['seq']
        data = self._fcache_get(key)
        if data is not None and seq >= self._seek['shown']:
            self._seek['shown'] = seq
            self._render_frame(data)
            self.tl_status.config(text='')
            return
        req = (self._seek['gen'], self.d_path, t, wid, key, seq)
        if self._seek['busy']:
            self._seek['pending'] = req      # 合并：只保留最新一个请求
        else:
            self._run_seek(req)

    def _run_seek(self, req):
        gen, path, t, wid, key, seq = req
        self._seek['busy'] = True
        self.tl_status.config(text='取帧中…')

        def work():
            return grab_frame(path, t, width=wid)

        def done(data):
            self._seek['busy'] = False
            if gen == self._seek['gen']:
                if data:
                    self._fcache_put(key, data)
                    if seq >= self._seek['shown']:      # 丢掉迟到的旧帧，避免画面倒退
                        self._seek['shown'] = seq
                        self._render_frame(data)
                self.tl_status.config(text='')
            nxt = self._seek['pending']
            self._seek['pending'] = None
            if nxt is not None and nxt[0] == self._seek['gen']:
                self._run_seek(nxt)
        self.async_do(work, done)

    def _render_frame(self, data):
        try:
            from io import BytesIO
            im = Image.open(BytesIO(data)).convert('RGB')
            maxw, maxh = self._preview_box()
            im.thumbnail((maxw, maxh))
            self._dp = ImageTk.PhotoImage(im)
            self.d_preview.config(image=self._dp, text='')
        except Exception as e:
            log('render frame err %s' % e)

    def _preview_box(self):
        try:
            w = self.d_preview.winfo_width() - 8
            h = self.d_preview.winfo_height() - 8
        except Exception:
            w, h = 0, 0
        if w < 240 or h < 160:      # 首次布局前 get 到 1x1，回退到默认尺寸
            w, h = 900, 560
        return int(w), int(h)

    def _step(self, delta):
        if not self.d_fps:
            return
        f = int(round(self.d_time * self.d_fps)) + delta
        if self.d_total:
            f = max(0, min(self.d_total - 1, f))
        else:
            f = max(0, f)
        self._seek_to(f / self.d_fps, precise=True)

    def _jump(self, t):
        """t<0 表示跳到最后一帧。"""
        if t is None:
            return
        if t < 0:
            self._seek_to(max(0.0, self.d_dur - (1.0 / self.d_fps if self.d_fps else 0.04)), precise=True)
        else:
            self._seek_to(t, precise=True)

    def _typing(self):
        """在输入框里按方向键时不要抢焦点。"""
        try:
            w = self.root.focus_get()
            return isinstance(w, (tk.Entry, tk.Text))
        except Exception:
            return False

    def _key_step(self, ev, delta):
        if self.page != 'detail' or self._typing():
            return
        if (ev.state & 0x0001) and self.d_fps:      # Shift：按秒跳
            self._seek_to(self.d_time + delta * 5, precise=True)
        else:
            self._step(delta)
        return 'break'

    def _key_jump(self, ev, where):
        if self.page != 'detail' or self._typing():
            return
        self._jump(0.0 if where == 0 else -1.0)
        return 'break'
    # ---------- 项目页 ----------
    def set_sort(self, key):
        self.sort_key = key
        names = {'manual': '手动顺序', 'default': '分组 + 名称', 'rating': '评分 高→低',
                 'added': '添加时间 新→旧', 'dur': '时长 长→短', 'size': '文件 大→小', 'name': '名称'}
        self.sort_btn.config(text='排序：%s' % names.get(key, '默认'))
        if self.page == 'items':
            self.load_items()

    def toggle_search_scope(self):
        self.search_all = not self.search_all
        self.scope_btn.config(text='搜索：全库' if self.search_all else '搜索：本项',
                              fg=TAG_FG if self.search_all else BTN_FG)
        if self.page == 'items':
            self.load_items()

    def clear_search(self):
        self._ph_on = False
        self.search.delete(0, 'end')
        self.search.config(fg=FG)
        self.kw = ''
        if self.page == 'items':
            self.load_items()
        elif self.page == 'projects':
            self.render_projects()

    def _push_undo(self, label, changes):
        """记录「改之前的值」，供 Ctrl+Z 回退。changes = [(id, 列名, 旧值), ...]"""
        if not changes:
            return
        self._undo.append((label, list(changes)))
        if len(self._undo) > 10:
            self._undo.pop(0)
        self._hint('已修改 %d 条 · Ctrl+Z 撤销' % len({c[0] for c in changes}))

    def _snapshot_row(self, iid):
        """取整行（按真实列名），用于 Ctrl+Z 把删掉的记录插回去。"""
        try:
            cols = [r[1] for r in self.con.execute('PRAGMA table_info(items)')]
            vals = self.con.execute('SELECT * FROM items WHERE id=?', (iid,)).fetchone()
            if not vals:
                return None
            return (cols, tuple(vals))
        except Exception as e:
            log('snapshot err %s' % e)
            return None

    def undo(self, ev=None):
        if not self._undo:
            self._hint('没有可撤销的操作')
            return 'break'
        try:
            self.set_setting('guide_undo_done', 1)
        except Exception:
            pass
        label, changes = self._undo.pop()
        try:
            for iid, col, old in changes:
                if iid == '__restore__':
                    cols, vals = col, old
                    d = dict(zip(cols, vals))
                    rid, rpath = d.get('id'), d.get('path')
                    # 用 OR REPLACE 会撞 path UNIQUE：把「移除后又重新导入」的新记录覆盖掉
                    if rid is not None and self.con.execute(
                            'SELECT 1 FROM items WHERE id=?', (rid,)).fetchone():
                        log('undo restore: id %s 已被占用，跳过' % rid)
                        skipped += 1
                        continue
                    if rpath and self.con.execute(
                            'SELECT 1 FROM items WHERE path=?', (rpath,)).fetchone():
                        log('undo restore: path 已存在（重新导入过），跳过以免覆盖')
                        skipped += 1
                        continue
                    self.con.execute('INSERT INTO items(%s) VALUES(%s)'
                                     % (','.join(cols), ','.join('?' * len(cols))), vals)
                    continue
                if col not in ('tags', 'note', 'project', 'grp', 'rating',
                               'cam_rating', 'cam_label', 'camera'):
                    continue
                self.con.execute('UPDATE items SET %s=? WHERE id=?' % col, (old, iid))
            self.con.commit()
            log('undo: %s (%d changes, %d skipped)' % (label, len(changes), skipped))
            if skipped:
                self._hint('已撤销：%s（有 %d 条因 id/路径冲突未恢复）' % (label, skipped))
            if label == '相似图清理':
                messagebox.showinfo('撤销提示',
                                    '记录已恢复，但文件还在 Windows 回收站里——\n'
                                    '请到回收站把文件还原回原位置，否则记录会显示「文件不存在」。')
        except Exception as e:
            log('undo err %s' % e)
            self._hint('撤销失败')
            return 'break'
        self._hint('已撤销：' + label)
        if self.page == 'items':
            self.load_items()
        elif self.page == 'projects':
            self.render_projects()
        elif self.page == 'detail':
            self.show_items()
        return 'break'

    def _hint(self, text, ms=4000):
        try:
            self.hint_lbl.config(text=text, fg=TAG_FG)
            self.root.after(ms, lambda: self.hint_lbl.config(
                text='1–5 打分 · 0 清除 · P 精选 · X 废片 · Enter 打开 · ←→ 移动 · F1 教程',
                fg=DIM))
        except Exception:
            pass

    def on_search(self):
        if getattr(self, '_ph_on', False):
            self.kw = ''
        else:
            self.kw = self.search.get().strip().lower()
        if self.project:
            self.load_items()
        else:
            self.render_projects()

    def set_proj_view(self, key, refresh=True):
        self.proj_view = key
        for k, c in getattr(self, 'proj_view_chips', {}).items():
            on = (k == key)
            c.config(bg=ACCENT if on else BTN, fg='white' if on else BTN_FG)
        if refresh and self.page == 'projects':
            self.render_projects()

    def set_project_archived(self, project, archived):
        self.con.execute('INSERT INTO projects(name, archived) VALUES(?, ?) '
                         'ON CONFLICT(name) DO UPDATE SET archived=excluded.archived',
                         (project, 1 if archived else 0))
        self.con.commit()
        log('project %s archived=%s' % (project, archived))
        if self.page == 'projects':
            self.render_projects()

    def render_projects(self):
        self._drain_thumbs()
        for w in self.proj_inner.winfo_children():
            w.destroy()
        self._empty_projects()
        self.proj_imgs = {}
        rows = list(self.con.execute('''SELECT COALESCE(project,'未分类') p, COUNT(*) c,
                                        SUM(dur) d, SUM(size) s,
                                        MAX(COALESCE(added,0)) a, MAX(COALESCE(touched,0)) t
                                        FROM items GROUP BY p'''))
        if self.kw:
            rows = [r for r in rows if self.kw in (r[0] or '').lower()]
        try:
            arch = {r[0]: (r[1] or 0) for r in
                    self.con.execute('SELECT name, COALESCE(archived,0) FROM projects')}
        except Exception:
            arch = {}
        act = [r for r in rows if not arch.get(r[0])]
        past = [r for r in rows if arch.get(r[0])]
        self.proj_view_chips['active'].config(text='进行中 %d' % len(act))
        self.proj_view_chips['past'].config(text='往期 %d' % len(past))
        self.proj_view_chips['all'].config(text='全部 %d' % len(rows))
        view = getattr(self, 'proj_view', 'active')
        if view == 'active':
            rows = act
        elif view == 'past':
            rows = past
        rows.sort(key=lambda r: -max(r[4] or 0, r[5] or 0))     # 最近活动优先
        if not rows:
            self._proj_view_hint(len(past), len(act))
        self.proj_count.config(text='%d 个项目' % len(rows))
        off_cnt = {}
        for pj, pp in self.con.execute("SELECT COALESCE(project,'未分类'), path FROM items"):
            if is_offline(pp):
                off_cnt[pj] = off_cnt.get(pj, 0) + 1
        _w = self.proj_canvas.winfo_width()
        cols = max(1, (_w - z(20)) // (z(CARD_W) + z(20))) if _w > z(100) else 3
        self.pcols = cols
        _off = max(0, (cols - len(rows)) // 2) if len(rows) < cols else 0
        for i, (p, c, d, s, a, t) in enumerate(rows):
            cover = self.project_cover(p)
            off = is_offline(cover)
            meta = f'{c} 条 · {round((d or 0) / 60, 1)} 分钟'
            last = max(a or 0, t or 0)
            if last:
                days = int((time.time() - last) / 86400)
                meta += ' · ' + ('今天' if days <= 0 else ('昨天' if days == 1 else '%d 天前' % days))
            if off_cnt.get(p):
                meta += ' · 缺盘 %d' % off_cnt[p]
            if arch.get(p):
                meta += ' · 往期'
            self.render_card(self.proj_inner, i + _off if i < cols else i, cols, p, meta,
                             badge='', dur_text='',
                             cover=cover, offline=off,
                             on_click=lambda e, pp=p: self.show_items(pp),
                             on_right=lambda e, pp=p: self.proj_menu(e, pp))
        self._flush_thumbs(self.proj_canvas, self.proj_inner)

    def _proj_view_hint(self, n_past, n_active):
        """列表为空时给一句解释（用 grid，和卡片一致）。"""
        view = getattr(self, 'proj_view', 'active')
        if view == 'active' and n_past:
            txt = '没有「进行中」的项目 —— 有 %d 个已归到往期，切上面的「往期」看看' % n_past
        elif view == 'past':
            txt = '往期还是空的 —— 做完的项目在项目页右键「标记为往期」'
        elif self.kw:
            txt = '没有匹配「%s」的项目' % self.kw
        else:
            return
        box = SW.Frame(self.proj_inner, bg=BG)
        box.grid(row=0, column=0, sticky='w', padx=z(30), pady=z(40))
        SW.Label(box, text=txt, bg=BG, fg=DIM, font=('Microsoft YaHei', 10)).pack(anchor='w')

    def _empty_projects(self):
        total = self.con.execute('SELECT COUNT(*) FROM items').fetchone()[0]
        if total:
            return
        box = SW.Frame(self.proj_inner, bg=BG)
        box.pack(anchor='center', pady=z(90))
        SW.Label(box, text='素材库还是空的', bg=BG, fg=FG,
                 font=('Microsoft YaHei', 14, 'bold')).pack()
        SW.Label(box, text='选一个素材文件夹开始扫描，或者直接从 SD 卡拷进来。',
                 bg=BG, fg=DIM, font=('Microsoft YaHei', 10)).pack(pady=(z(6), z(16)))
        rowb = SW.Frame(box, bg=BG)
        rowb.pack()
        SW.Button(rowb, text='扫描文件夹', command=self.scan_folder, bg=ACCENT, fg='white',
                  relief='flat', font=('Microsoft YaHei', 10), padx=z(18), pady=z(6), bd=0,
                  cursor='hand2').pack(side='left', padx=z(6))
        SW.Button(rowb, text='从 SD 卡拷入', command=self.open_card_copy, bg=BTN, fg=BTN_FG,
                  relief='flat', font=('Microsoft YaHei', 10), padx=z(18), pady=z(6), bd=0,
                  cursor='hand2').pack(side='left', padx=z(6))
        SW.Button(rowb, text='新手引导', command=self.open_help, bg=BTN, fg=BTN_FG,
                  relief='flat', font=('Microsoft YaHei', 10), padx=z(18), pady=z(6), bd=0,
                  cursor='hand2').pack(side='left', padx=z(6))
        SW.Label(box, text='F1 随时打开新手引导', bg=BG, fg=DIM,
                 font=('Microsoft YaHei', 9)).pack(pady=(z(14), 0))

    # ---------- 素材页 ----------
    def render_tagbar(self):
        for w in self.tagbar.winfo_children():
            w.destroy()
        if getattr(self, 'search_all', False) and self.kw and self.items:
            present = [(r[5] or '',) for r in self.items]      # 全库结果：用当前结果集
        else:
            present = self.con.execute(
                "SELECT tags FROM items WHERE COALESCE(project,'未分类')=?",
                (self.project,)).fetchall()
        have = set()
        for (t,) in present:
            for x in (t or '').replace('，', ',').split(','):
                x = x.strip()
                if x:
                    have.add(x)
        shown = 0
        for gname, opts in self.tag_groups:
            # 色彩已经有了独立的一行筛选，这里不再重复一遍
            if opts and all(o in COLOR_TAGS for o in opts):
                continue
            usable = [o for o in opts if o in have]
            if not usable:
                continue
            row = SW.Frame(self.tagbar, bg=BG)
            row.pack(fill='x')
            SW.Label(row, text=gname, bg=BG, fg=DIM, font=('Microsoft YaHei', 9), width=5,
                     anchor='w').pack(side='left', padx=(16, 2), pady=2)
            active = self.tag_filter.get(gname, '')
            for o in usable:
                on = (o == active)
                c = SW.Label(row, text=o, bg=ACCENT if on else BTN,
                             fg='white' if on else BTN_FG,
                             font=('Microsoft YaHei', 8), padx=8, pady=1, cursor='hand2')
                c.pack(side='left', padx=3, pady=2)
                c.bind('<Button-1>', lambda e, g=gname, t=o: self.set_tag_filter(g, t))
            shown += 1
        # 自定义标签（不在任何预设分组里）筛选时，也要有一行能看见、能取消
        custom = self.tag_filter.get('自定义', '')
        if custom:
            row = SW.Frame(self.tagbar, bg=BG)
            row.pack(fill='x')
            SW.Label(row, text='自定义', bg=BG, fg=DIM, font=('Microsoft YaHei', 9), width=5,
                     anchor='w').pack(side='left', padx=(16, 2), pady=2)
            c = SW.Label(row, text=custom + '  ✕', bg=ACCENT, fg='white',
                         font=('Microsoft YaHei', 8), padx=8, pady=1, cursor='hand2')
            c.pack(side='left', padx=3, pady=2)
            c.bind('<Button-1>', lambda e: self.set_tag_filter('自定义', custom))
            shown += 1
        if not shown:
            SW.Label(self.tagbar, text='（当前项目还没有任何标签，右键卡片可添加）', bg=BG, fg=DIM,
                     font=('Microsoft YaHei', 8), anchor='w').pack(fill='x', padx=16, pady=3)

    # 只有这些组是「一个素材只能有一个」；运镜天然可以同时「推+摇」，不能互斥
    EXCLUSIVE_GROUPS = ('色彩', '景别', '状态', '机位')

    def merge_tags(self, existing, incoming):
        """合并标签：单值组里只保留新来的那一个（「近景」顶掉「远景」）。"""
        owner = {}
        for gname, opts in self.tag_groups:
            if gname not in self.EXCLUSIVE_GROUPS:
                continue        # 多值组（运镜）不参与互斥
            for o in opts:
                owner[o] = gname
        cur = [t.strip() for t in (existing or '').replace('，', ',').split(',') if t.strip()]
        new = [t.strip() for t in (incoming or '').replace('，', ',').split(',') if t.strip()]
        locked = set()
        for t in new:
            g = owner.get(t)
            if g:
                locked.add(g)
        out = []
        seen_group = {}
        for t in cur:
            g = owner.get(t)
            if g and g in locked:
                continue          # 同组旧标签被顶掉
            if g:
                if g in seen_group:
                    out[seen_group[g]] = None      # 历史遗留的同组冲突：保留后一个
                seen_group[g] = len(out)
            out.append(t)
        out = [t for t in out if t]
        for t in new:
            if t not in out:
                out.append(t)
        return ','.join(out)

    def all_tags(self, scope_all=False):
        """统计标签用量：[(标签, 条数, 所属分组或'')]，按条数从多到少。"""
        if scope_all:
            rows = self.con.execute('SELECT tags FROM items').fetchall()
        else:
            rows = self.con.execute(
                "SELECT tags FROM items WHERE COALESCE(project,'未分类')=?", (self.project,)).fetchall()
        cnt = collections.Counter()
        for (tags,) in rows:
            for t in (tags or '').replace('，', ',').split(','):
                t = t.strip()
                if t:
                    cnt[t] += 1
        owner = {}
        for gname, opts in self.tag_groups:
            for o in opts:
                owner.setdefault(o, gname)
        return [(t, c, owner.get(t, '')) for t, c in cnt.most_common()]

    def open_grid(self, ids=None):
        """选片网格：图片/视频混排，多选后批量打分、套标签、标废片。"""
        truncated = 0
        if ids is None:
            total_untagged = self.con.execute(
                "SELECT COUNT(*) FROM items WHERE COALESCE(tags,'')=''").fetchone()[0]
            rows = self.con.execute(
                "SELECT id FROM items WHERE COALESCE(tags,'')='' ORDER BY added DESC LIMIT 300"
            ).fetchall()
            ids = [r[0] for r in rows]
            truncated = max(0, total_untagged - len(ids))
            title = '未打标的素材'
        else:
            title = '这批新导入的素材'
        if not ids:
            messagebox.showinfo('选片网格', '没有需要打标的素材。')
            return

        rows = []
        for i in range(0, len(ids), 200):
            chunk = ids[i:i + 200]
            q = ('SELECT id, path, name, tags, COALESCE(rating,0), dur, res, fps, codec FROM items'
                 ' WHERE id IN (%s)' % ','.join('?' * len(chunk)))
            rows.extend(self.con.execute(q, chunk).fetchall())
        order = {v: k for k, v in enumerate(ids)}
        rows.sort(key=lambda r: order.get(r[0], 0))

        dlg = SW.Toplevel(self.root)
        dlg.title('选片网格')
        sw_, sh_ = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = min(z(1240), sw_ - z(80)), min(z(780), sh_ - z(80))
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw_ - W) // 2, (sh_ - H) // 2))
        dlg.configure(bg=BG)
        self.popup(dlg)

        sel = set()
        cards = {}
        state = {}

        head = SW.Frame(dlg, bg=HEAD)
        head.pack(fill='x')
        if truncated:
            title = '%s（还有 %d 条未显示）' % (title, truncated)
        SW.Label(head, text=title, bg=HEAD, fg=FG,
                 font=('Microsoft YaHei', 11, 'bold')).pack(side='left', padx=z(14), pady=z(9))
        cnt_lbl = SW.Label(head, text='', bg=HEAD, fg=ACCENT,
                           font=('Microsoft YaHei', 9))
        cnt_lbl.pack(side='left', padx=z(8))

        main = SW.Frame(dlg, bg=BG)
        main.pack(fill='both', expand=True)

        gridwrap = SW.Frame(main, bg=BG)
        gridwrap.pack(side='left', fill='both', expand=True, padx=z(8), pady=z(6))
        canvas = tk.Canvas(gridwrap, bg=BG, highlightthickness=0, bd=0)
        sb = tk.Scrollbar(gridwrap, command=canvas.yview, width=z(12))
        canvas.config(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)
        inner = SW.Frame(canvas, bg=BG)
        win = canvas.create_window((0, 0), window=inner, anchor='nw')
        inner.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>', lambda e: canvas.itemconfigure(win, width=e.width))

        side = SW.Frame(main, bg=PANEL, width=z(330))
        side.pack(side='right', fill='y', padx=(0, z(8)), pady=z(6))
        side.pack_propagate(False)

        def refresh_cnt():
            try:
                cnt_lbl.config(text='已选 %d / %d' % (len(sel), len(rows)))
            except Exception:
                pass
            for iid, cell in cards.items():
                on = iid in sel
                try:
                    cell.config(highlightbackground=(ACCENT if on else LINE))
                    cell.badge.config(text=('✓' if on else ''),
                                      bg=(ACCENT if on else PANEL))
                except Exception:
                    pass

        def toggle(iid):
            state['cur'] = iid
            if iid in sel:
                sel.discard(iid)
            else:
                sel.add(iid)
            refresh_cnt()

        def select_all():
            sel.clear()
            sel.update(r_[0] for r_ in rows)
            refresh_cnt()

        def invert():
            for r_ in rows:
                if r_[0] in sel:
                    sel.discard(r_[0])
                else:
                    sel.add(r_[0])
            refresh_cnt()

        def only_untagged():
            sel.clear()
            sel.update(iid for iid, p, n, tags, *_ in rows if not (tags or '').strip())
            refresh_cnt()

        def clear_sel():
            sel.clear()
            refresh_cnt()

        cols = 4
        TW, TH = 175, 112     # 逻辑值，place() 会自己缩放

        def build_cell(idx, row):
            iid, path, name, tags, rating, dur, res, fps, codec = row
            r_, c_ = divmod(idx, cols)
            cell = SW.Frame(inner, bg=PANEL, highlightthickness=2, highlightbackground=LINE,
                            width=181, height=158)      # 子控件全用 place，必须给死尺寸
            cell.grid(row=r_, column=c_, padx=4, pady=4)
            cell.grid_propagate(False)
            holder = SW.Label(cell, text='…', bg='#05070a', fg=DIM,
                              font=('Microsoft YaHei', 8))
            holder.place(x=2, y=2, width=TW, height=TH)
            badge = SW.Label(cell, text='', bg=ACCENT, fg='white',
                             font=('Microsoft YaHei', 8, 'bold'))
            badge.place(x=4, y=4, width=20, height=20)
            name_lbl = SW.Label(cell, text=(name or '')[:26], bg=PANEL, fg=FG,
                                font=('Microsoft YaHei', 8), anchor='w')
            name_lbl.place(x=4, y=TH + 6, width=TW - 8)
            star = SW.Label(cell, text=('★' * rating) if rating else '',
                            bg=PANEL, fg='#f2cc60', font=('Microsoft YaHei', 8), anchor='w')
            star.place(x=4, y=TH + 24, width=TW - 8)
            cell.badge = badge
            cell.star = star
            cell.rate = rating or 0
            cell.path = path
            cell.name = name
            cards[iid] = cell
            for w in (cell, holder, name_lbl, star, badge):
                w.bind('<Button-1>', lambda e, i=iid: toggle(i))
            if path and os.path.exists(path):
                self._thumb_pool(path, lambda t, h=holder: self._grid_thumb(h, t, TW, TH),
                                 z(TW), z(TH))
            else:
                holder.config(text='%s 未连接' % drive_of(path))
            return cell

        # 卡片分批建：先让窗口出来，再一帧一帧往里填，别让界面卡住十几秒
        pending = list(enumerate(rows))

        def pump_cells():
            if not dlg.winfo_exists():
                return
            t0 = time.time()
            while pending and (time.time() - t0) < 0.018:
                idx, row = pending.pop(0)
                try:
                    build_cell(idx, row)
                except Exception as e:
                    log('grid cell err %s' % e)
            if pending:
                dlg.after(10, pump_cells)

        pump_cells()

        # 右侧操作
        SW.Label(side, text='批量操作', bg=PANEL, fg=FG, font=('Microsoft YaHei', 10, 'bold')).pack(
            anchor='w', padx=z(12), pady=(z(12), z(4)))

        rbox = SW.Frame(side, bg=PANEL)
        rbox.pack(fill='x', padx=z(10))
        for text, fn in (('全选', select_all), ('反选', invert),
                         ('只选未打标', only_untagged), ('取消选择', clear_sel)):
            SW.Button(rbox, text=text, command=fn, bg=BTN, fg=BTN_FG, relief='flat',
                      font=('Microsoft YaHei', 8), pady=z(3), bd=0,
                      cursor='hand2').pack(side='left', padx=z(2))

        SW.Label(side, text='评分', bg=PANEL, fg=DIM, font=('Microsoft YaHei', 9)).pack(
            anchor='w', padx=z(12), pady=(z(10), z(2)))
        srow = SW.Frame(side, bg=PANEL)
        srow.pack(fill='x', padx=z(12))
        for n in range(1, 6):
            SW.Label(srow, text='★', bg=PANEL, fg='#f2cc60', font=('Microsoft YaHei', 13),
                     cursor='hand2').pack(side='left', padx=z(2))
            srow.winfo_children()[-1].bind('<Button-1>', lambda e, v=n: apply_rating(v))

        SW.Label(side, text='标签（点一下即套到选中）', bg=PANEL, fg=DIM,
                 font=('Microsoft YaHei', 9)).pack(anchor='w', padx=z(12), pady=(z(8), z(2)))
        read_tags, picker = self.build_tag_picker(side, '')
        picker.pack(fill='x', padx=z(10))

        def apply_tags():
            tags_v = read_tags().strip()
            if not sel or not tags_v:
                return
            ids = list(sel)
            try:
                cur_tags = dict(self.con.execute(
                    'SELECT id, COALESCE(tags,"") FROM items WHERE id IN (%s)'
                    % ','.join('?' * len(ids)), ids).fetchall())
                now = time.time()
                rows_up = [(self.merge_tags(cur_tags.get(i, ''), tags_v), now, i) for i in ids]
                self.con.executemany('UPDATE items SET tags=?, touched=? WHERE id=?', rows_up)
                self.con.commit()
            except Exception as e:
                log('grid apply tags err %s' % e)
                try:
                    self.con.rollback()
                except Exception:
                    pass
                messagebox.showerror('打标签', '写入失败，已回滚：%s' % e)
                return
            repaint_cards()
            log('grid apply tags: %d items %r' % (len(sel), tags_v))
            self._hint('已给 %d 条加上标签' % len(sel))

        def repaint_cards(iids=None, rating=None):
            """批量操作后立刻刷新卡片（以前只写库，界面不变，看着像没生效）。"""
            for iid in (iids if iids is not None else list(sel)):
                cell = cards.get(iid)
                if cell is None:
                    continue
                try:
                    if rating is None:
                        row = self.con.execute('SELECT COALESCE(rating,0) FROM items WHERE id=?',
                                               (iid,)).fetchone()
                        val = int(row[0]) if row else 0
                    else:
                        val = rating
                    cell.rate = val
                    cell.star.config(text=('★' * val) if val else '')
                except Exception as e:
                    log('grid repaint err %s' % e)

        def apply_rating(v):
            if not sel:
                return
            ids = list(sel)
            try:
                old_ratings = dict(self.con.execute(
                    'SELECT id, COALESCE(rating,0) FROM items WHERE id IN (%s)'
                    % ','.join('?' * len(ids)), ids).fetchall())
                self._push_undo('网格打分', [(i, 'rating', old_ratings.get(i, 0)) for i in ids])
                now = time.time()
                self.con.executemany('UPDATE items SET rating=?, touched=? WHERE id=?',
                                     [(v, now, i) for i in ids])
                self.con.commit()
            except Exception as e:
                log('grid rating err %s' % e)
                try:
                    self.con.rollback()
                except Exception:
                    pass
                messagebox.showerror('评分', '写入失败，已回滚：%s' % e)
                return
            repaint_cards(rating=v)
            log('grid rating: %d items -> %d' % (len(sel), v))
            self._hint('已给 %d 条打 %d 星' % (len(sel), v))

        def apply_waste():
            if not sel:
                return
            ids = list(sel)
            try:
                cur_tags = dict(self.con.execute(
                    'SELECT id, COALESCE(tags,"") FROM items WHERE id IN (%s)'
                    % ','.join('?' * len(ids)), ids).fetchall())
                now = time.time()
                rows_up = [(self.merge_tags(cur_tags.get(i, ''), '废片'), now, i) for i in ids]
                self.con.executemany('UPDATE items SET tags=?, touched=? WHERE id=?', rows_up)
                self.con.commit()
            except Exception as e:
                log('grid waste err %s' % e)
                try:
                    self.con.rollback()
                except Exception:
                    pass
                messagebox.showerror('标废片', '写入失败，已回滚：%s' % e)
                return
            repaint_cards()
            self._hint('已把 %d 条标为废片（未删除文件）' % len(sel))

        SW.Button(side, text='把选中的标为废片（X）', command=apply_waste, bg='#9e6a03',
                  fg='white', relief='flat', font=('Microsoft YaHei', 9), pady=z(4), bd=0,
                  cursor='hand2').pack(fill='x', padx=z(12), pady=(z(10), 0))
        SW.Label(side, text='只打标，不删文件', bg=PANEL, fg=DIM,
                 font=('Microsoft YaHei', 7)).pack(anchor='w', padx=z(12))

        def done():
            self.load_items()
            try:
                dlg.grab_release()
            except Exception:
                pass
            dlg.destroy()

        bar = SW.Frame(dlg, bg=HEAD)
        bar.pack(fill='x', side='bottom')
        SW.Label(bar, text='空格 预览 · 1–5 打分 · 0 清除 · P 精选 · X 废片 · Ctrl+A 全选 · Esc 退出',
                 bg=HEAD, fg=DIM, font=('Microsoft YaHei', 8)).pack(side='left', padx=z(12), pady=z(8))
        SW.Button(bar, text='套上上面的标签', command=apply_tags, bg='#238636', fg='white',
                  relief='flat', font=('Microsoft YaHei', 9), padx=z(12), pady=z(4), bd=0,
                  cursor='hand2').pack(side='right', padx=z(6), pady=z(6))
        SW.Button(bar, text='完成', command=done, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=z(14), pady=z(4), bd=0,
                  cursor='hand2').pack(side='right', padx=z(6), pady=z(6))

        dlg.bind('<Escape>', lambda e: done())
        dlg.bind('<Control-a>', lambda e: (select_all(), 'break')[-1])
        # 提示条上写的键必须真的能用，否则就是骗人
        for _n in range(1, 6):
            dlg.bind(str(_n), lambda e, v=_n: (apply_rating(v), 'break')[-1])
        dlg.bind('0', lambda e: (apply_rating(0), 'break')[-1])
        dlg.bind('p', lambda e: (apply_one_tag('精选'), 'break')[-1])
        dlg.bind('P', lambda e: (apply_one_tag('精选'), 'break')[-1])
        dlg.bind('x', lambda e: (apply_waste(), 'break')[-1])
        dlg.bind('X', lambda e: (apply_waste(), 'break')[-1])

        def apply_one_tag(tag):
            if not sel:
                return
            for iid in sel:
                row = self.con.execute('SELECT tags FROM items WHERE id=?', (iid,)).fetchone()
                merged = self.merge_tags((row[0] if row else '') or '', tag)
                self.con.execute('UPDATE items SET tags=?, touched=? WHERE id=?',
                                 (merged, time.time(), iid))
            self.con.commit()
            self._hint('已给 %d 条标「%s」' % (len(sel), tag))
        # 空格：把最后点过的那张放大看
        def preview():
            iid = state.get('cur') or (next(iter(sel)) if sel else None)
            if not iid:
                return
            row = self.con.execute('SELECT path, name FROM items WHERE id=?', (iid,)).fetchone()
            if not row:
                return
            self.async_do(lambda p=row[0]: thumb(p, wid=z(1400)),
                          lambda t, n=row[1]: self._grid_preview(t, n))
        dlg.bind('<space>', lambda e: (preview(), 'break')[-1])
        refresh_cnt()

    def open_tag_search(self):
        """标签检索：可搜自定义标签，点一下即按它筛选。"""
        dlg = SW.Toplevel(self.root)
        dlg.title('标签检索')
        sw_, sh_ = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = min(z(620), sw_ - z(120)), min(z(560), sh_ - z(120))
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw_ - W) // 2 - z(160), (sh_ - H) // 2))
        dlg.configure(bg=BG)
        self.popup(dlg)

        SW.Label(dlg, text='标签检索', bg=BG, fg=FG, font=('Microsoft YaHei', 12, 'bold')).pack(
            anchor='w', padx=z(16), pady=(z(12), z(2)))
        sw_row = SW.Frame(dlg, bg=BG)
        sw_row.pack(fill='x', padx=z(16), pady=(0, z(6)))
        v_all = tk.BooleanVar(value=False)
        SW.Checkbutton(sw_row, text='全库统计（默认只统计当前项目）', variable=v_all, bg=BG,
                       fg=BTN_FG, selectcolor=BTN, activebackground=BG,
                       activeforeground='white', font=('Microsoft YaHei', 8), bd=0,
                       highlightthickness=0).pack(side='left')

        ent = SW.Entry(dlg, bg=HEAD, fg=FG, insertbackground=FG, relief='flat',
                       highlightthickness=1, highlightbackground=LINE,
                       font=('Microsoft YaHei', 10))
        ent.pack(fill='x', padx=z(16), pady=(0, z(6)), ipady=z(4))
        ent.insert(0, '输入标签名筛选，回车或双击应用…')
        ent.config(fg=DIM)
        ph = {'on': True}

        hint = SW.Label(dlg, text='', bg=BG, fg=DIM, font=('Microsoft YaHei', 8))
        hint.pack(anchor='w', padx=z(16))

        lb = tk.Listbox(dlg, bg=BG, fg=BTN_FG, selectbackground=ACCENT,
                        selectforeground='white', relief='flat', font=('Microsoft YaHei', 9),
                        highlightthickness=1, highlightbackground=LINE, activestyle='none')
        lb.pack(fill='both', expand=True, padx=z(16), pady=(z(4), z(6)))
        state = {'tags': []}

        def reload(*_):
            q = '' if ph['on'] else ent.get().strip().lower()
            state['tags'] = [t for t in self.all_tags(v_all.get())
                             if not q or q in t[0].lower()]
            lb.delete(0, 'end')
            for t, c, g in state['tags']:
                lb.insert('end', '%-22s  %3d 条%s' % (t, c, ('   [' + g + ']') if g else '   [自定义]'))
            hint.config(text='共 %d 个标签%s' % (len(state['tags']),
                                              '' if ph['on'] else '（匹配「%s」）' % ent.get().strip()))

        def in_(e=None):
            if ph['on']:
                ent.delete(0, 'end')
                ent.config(fg=FG)
                ph['on'] = False
        ent.bind('<FocusIn>', in_)
        ent.bind('<KeyRelease>', reload)

        def apply_sel(*_):
            sel = lb.curselection()
            if not sel:
                return
            tag = state['tags'][sel[0]][0]
            idx = [i for i, r in enumerate(self.items) if tag in (r[5] or '')]
            self.tag_filter = {'自定义': tag}
            self.render_tagbar()
            self.load_items()
            log('tag search apply: %s (%d in project)' % (tag, len(idx)))
            try:
                dlg.grab_release()
            except Exception:
                pass
            dlg.destroy()

        lb.bind('<Double-Button-1>', apply_sel)
        def apply_first(event=None):
            if not state['tags']:
                return 'break'
            lb.selection_clear(0, 'end')
            lb.selection_set(0)
            apply_sel()
            return 'break'
        ent.bind('<Return>', apply_first)
        ent.bind('<Down>', lambda e: (lb.focus_set(),
                                      lb.selection_set(0) if state['tags'] else None))

        bar = SW.Frame(dlg, bg=BG)
        bar.pack(fill='x', padx=z(16), pady=(0, z(12)))
        SW.Button(bar, text='按这个标签筛选', command=apply_sel, bg='#238636', fg='white',
                  relief='flat', font=('Microsoft YaHei', 9), padx=z(14), pady=z(5), bd=0,
                  cursor='hand2').pack(side='right')
        SW.Button(bar, text='关闭', command=dlg.destroy, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=z(14), pady=z(5), bd=0,
                  cursor='hand2').pack(side='right', padx=z(8))
        reload()

    def set_tag_filter(self, group, tag):
        if self.tag_filter.get(group) == tag:
            self.tag_filter.pop(group, None)
        else:
            self.tag_filter[group] = tag
        self.render_tagbar()
        self.load_items()

    def load_items(self):
        q = '''SELECT id, path, name, project, grp, tags, note, dur, res, fps, codec, size, mtime, added,
                      COALESCE(rating,0), COALESCE(cam_rating,0), COALESCE(cam_label,''),
                      COALESCE(camera,'')
               FROM items WHERE 1=1'''
        args = []
        if not (self.search_all and self.kw):
            q += " AND COALESCE(project,'未分类')=?"
            args.append(self.project)
        if self.res_filter:
            q += ' AND res LIKE ?'
            args.append('%' + ('3840' if self.res_filter == '4K' else '2688' if self.res_filter == '2.7K' else '1920') + '%')
        if self.rating_filter == 'pos':
            q += ' AND COALESCE(rating,0) > 0'
        elif self.rating_filter == 'zero':
            q += ' AND COALESCE(rating,0) = 0'
        elif self.rating_filter == 'ge4':
            q += ' AND COALESCE(rating,0) >= 4'
        elif self.rating_filter in ('1', '2', '3', '4', '5'):
            q += ' AND COALESCE(rating,0) = ?'
            args.append(int(self.rating_filter))
        if self.cam_filter:
            if self.cam_filter == '(未记录)':
                q += " AND COALESCE(camera,'')=''"
            else:
                q += " AND COALESCE(camera,'')=?"
                args.append(self.cam_filter)
        if self.cs_filter:
            q += " AND (',' || COALESCE(tags,'') || ',') LIKE ? ESCAPE '\\'"
            args.append('%%,%s,%%' % like_escape(self.cs_filter))
        for g, t in self.tag_filter.items():
            q += " AND (',' || COALESCE(tags,'') || ',') LIKE ? ESCAPE '\\'"
            args.append('%%,%s,%%' % like_escape(t))
        if self.kw:
            q += (" AND (lower(name) LIKE ? ESCAPE '\\' OR lower(tags) LIKE ? ESCAPE '\\'"
                  " OR lower(note) LIKE ? ESCAPE '\\')")
            a = '%%%s%%' % like_escape(self.kw)
            args += [a, a, a]
        q += {'manual': ' ORDER BY COALESCE(sort_order, 900000), COALESCE(grp,""), name',
              'rating': ' ORDER BY COALESCE(rating,0) DESC, name',
              'added': ' ORDER BY COALESCE(added,0) DESC',
              'mtime': ' ORDER BY COALESCE(mtime,0) DESC, name',
              'dur': ' ORDER BY COALESCE(dur,0) DESC',
              'size': ' ORDER BY COALESCE(size,0) DESC',
              'name': ' ORDER BY name',
              }.get(getattr(self, 'sort_key', 'default'), ' ORDER BY grp, name')
        self.items = list(self.con.execute(q, args))
        # 类型筛选放在 Python 里做：扩展名判断比 SQL LIKE 清晰
        if self.kind_filter:
            want = ('video',) if self.kind_filter == 'video' else ('image', 'raw')
            self.items = [r for r in self.items if kind_of(r[1]) in want]
        if self.search_all and self.kw:
            self.count_lbl.config(text='全库 %d 条' % len(self.items))
        else:
            self.count_lbl.config(text=f'{len(self.items)} 条')
        self.render_items()
        # 从详情返回：回到原来的滚动位置，并把焦点放回刚看的那条
        if getattr(self, '_return_scroll', None) is not None and getattr(self, '_return_id', None):
            pos, rid = self._return_scroll, self._return_id
            self._return_scroll = None
            try:
                target = next((c['idx'] for c in self.cards if c['row'][0] == rid), None)
                if target is None:
                    # 这条还没渲染：找到它的全局位置后把那一批补出来
                    for gi, rr in enumerate(self.items):
                        if rr[0] == rid:
                            self._ensure_rendered(gi)
                            break
            except Exception as e:
                log('return ensure err %s' % e)
            for c in self.cards:
                if c['row'][0] == rid:
                    self.kb_idx = c['idx']
                    break
            try:
                self.root.after(30, lambda: self.canvas.yview_moveto(pos))
            except Exception:
                pass

    def render_items(self):
        self._drain_thumbs()
        try:
            self.vols = {r[0]: (r[1] or '') for r in self.con.execute('SELECT id, vol FROM items')}
        except Exception:
            self.vols = {}
        for w in self.inner.winfo_children():
            w.destroy()
        self.imgs.clear()
        self.cards = []
        if not self.items:
            self._empty_items()
            return
        _w = self.canvas.winfo_width()
        cols = max(1, (_w - z(20)) // (z(CARD_W) + z(20))) if _w > z(100) else 3
        self.cols = cols
        if self.kb_idx >= len(self.items):
            self.kb_idx = max(0, len(self.items) - 1)
        self._rendered = 0
        self._more_btn = None
        try:
            self._paint_meta_filters()
        except Exception as ex:
            cbexc(ex)
        self._render_chunk()
        self._flush_thumbs(self.canvas, self.inner)

    RENDER_PAGE = 120

    def _render_chunk(self):
        """分页渲染：一次 120 张，剩下的滚到底/点按钮再画（原来一次性全画，几百条会卡 1~3 秒）。"""
        try:
            n = len(self.items)
            cols = self.cols
            start, end = self._rendered, min(self._rendered + self.RENDER_PAGE, n)
            if self._more_btn is not None:
                try:
                    self._more_btn.destroy()
                except Exception:
                    pass
                self._more_btn = None
            for i in range(start, end):
                r = self.items[i]
                (iid, path, name, proj, grp, tags, note, dur, res, fps, codec,
                 size, mtime, added, rating, cam_rating, cam_label, camera) = r
                _cam = (str(camera or '') if len(r) > 17 else '')[:16]
                _cs = color_of(tags)
                if self.project and proj == self.project:
                    meta = ' · '.join([x for x in (grp, res.replace('x', '×') if res else '', _cam, _cs) if x])
                else:
                    meta = ' · '.join([x for x in (proj, grp, _cam, _cs) if x])
                off = is_offline(path)
                kind = kind_of(path)
                if kind == 'video':
                    dur_text = f'{int(dur or 0)}s'
                elif kind == 'raw':
                    dur_text = 'RAW'
                else:
                    try:
                        w_, h_ = [int(v) for v in (res or '').lower().split('x')]
                        dur_text = ('%.1fMP' % (w_ * h_ / 1e6)) if (w_ and h_) else '—'
                    except Exception:
                        dur_text = '—'
                vol_bad = (not off) and vol_state(path, self.vols.get(iid, '')) == 'mismatch'
                card = self.render_card(
                    self.inner, i, cols, name, meta,
                    badge=(badge_of(res) if (not off and kind == 'video') else ''),
                    dur_text=dur_text, cover=path,
                    on_click=lambda e, rr=r: self.click_item(rr),
                    on_dbl=lambda e, rr=r: (self.open_detail(rr), 'break')[1],
                    on_right=lambda e, rr=r: self.item_menu(e, rr),
                    selected=(r[0] in self.selected), tags=tags, fps_text=fps_of(fps),
                    rating=rating or 0, offline=off, focus=(i == self.kb_idx and self.kb_active),
                    vol_bad=vol_bad, preview=path, drag_idx=i)
                self.cards.append({'idx': i, 'card': card, 'row': r})
            self._rendered = end
            if end < n:
                self._more_btn = SW.Button(
                    self.inner, text='加载更多（还剩 %d 条）' % (n - end),
                    command=self._load_more, bg=BTN, fg=BTN_FG, relief='flat',
                    font=('Microsoft YaHei', 9), padx=z(18), pady=z(6), bd=0, cursor='hand2')
                self._more_btn.grid(row=(max(0, end - 1) // max(1, cols)) + 2, column=0,
                                    columnspan=max(1, cols), pady=z(16))
            self._flush_thumbs(self.canvas, self.inner)
        except Exception as e:
            log('render chunk err %s' % e)

    def _load_more(self):
        self._render_chunk()
        self._flush_thumbs(self.canvas, self.inner)

    def _ensure_rendered(self, idx):
        """键盘走到还没画出来的条目时，先把那一批补上。"""
        try:
            while getattr(self, '_more_btn', None) is not None and idx >= self._rendered:
                self._render_chunk()
        except Exception as e:
            log('ensure rendered err %s' % e)

    def _empty_items(self):
        filtered = bool(self.res_filter or self.rating_filter or self.tag_filter or self.kw)
        box = SW.Frame(self.inner, bg=BG)
        box.grid(row=0, column=0, padx=z(60), pady=z(70), sticky='w')
        if filtered:
            SW.Label(box, text='这个筛选条件下没有素材', bg=BG, fg=FG,
                     font=('Microsoft YaHei', 12, 'bold')).pack(anchor='w')
            SW.Label(box, text='条件叠太多了，清掉一些再看。', bg=BG, fg=DIM,
                     font=('Microsoft YaHei', 9)).pack(anchor='w', pady=(z(4), z(12)))
            SW.Button(box, text='清除筛选', command=self.clear_filters, bg=ACCENT, fg='white',
                      relief='flat', font=('Microsoft YaHei', 10), padx=z(16), pady=z(5), bd=0,
                      cursor='hand2').pack(anchor='w')
        else:
            SW.Label(box, text='这个项目还没有素材', bg=BG, fg=FG,
                     font=('Microsoft YaHei', 12, 'bold')).pack(anchor='w')
            SW.Label(box, text='可以把文件夹/文件直接拖进窗口，或复制后按 Ctrl+V；也可以点下面的按钮。',
                     bg=BG, fg=DIM,
                     font=('Microsoft YaHei', 9)).pack(anchor='w', pady=(z(4), z(12)))
            r2 = SW.Frame(box, bg=BG)
            r2.pack(anchor='w')
            SW.Button(r2, text='扫描文件夹', command=self.scan_folder, bg=ACCENT, fg='white',
                      relief='flat', font=('Microsoft YaHei', 10), padx=z(16), pady=z(5), bd=0,
                      cursor='hand2').pack(side='left', padx=(0, z(8)))
            SW.Button(r2, text='拷卡', command=self.open_card_copy, bg=BTN, fg=BTN_FG,
                      relief='flat', font=('Microsoft YaHei', 10), padx=z(16), pady=z(5), bd=0,
                      cursor='hand2').pack(side='left')

    RENAME_TOKEN_HINT = ('可用占位符：{项目} {分组} {原名} {日期} {时间} {序号}；'
                         '序号从「起始」开始自动补零')

    def _rename_preview(self, rows, tpl, start, pad):
        """按模板生成新文件名；返回 [(id, 旧路径, 新路径, 是否有冲突)]。"""
        out = []
        used = set()
        for i, r in enumerate(rows):
            iid, path, name = r[0], r[1], r[2]
            proj = r[3] if len(r) > 3 else ''
            grp = r[4] if len(r) > 4 else ''
            base, ext = os.path.splitext(name)
            try:
                mt = float(r[12]) if len(r) > 12 and r[12] else 0.0
            except Exception:
                mt = 0.0
            if not mt:
                try:
                    mt = os.path.getmtime(path)
                except Exception:
                    mt = time.time()
            vals = {
                '{项目}': proj or '', '{分组}': grp or '',
                '{日期}': time.strftime('%m%d', time.localtime(mt)),
                '{时间}': time.strftime('%H%M', time.localtime(mt)),
                '{序号}': str(start + i).zfill(pad),
                '{原名}': base,          # 必须最后替换：原文件名里可能含其它占位符字样
            }
            newbase = tpl
            for k, v in vals.items():
                newbase = newbase.replace(k, v)
            newbase = re.sub(r'[\\/:*?"<>|]', '_', newbase).strip() or base
            newname = newbase + ext
            dst = os.path.join(os.path.dirname(path), newname)
            conflict = (newname.lower() in used) or (os.path.normcase(os.path.abspath(dst))
                                                     != os.path.normcase(os.path.abspath(path))
                                                     and os.path.exists(dst))
            used.add(newname.lower())
            out.append((iid, path, dst, conflict))
        return out

    def open_dedupe(self):
        """相似图查重：算 dHash → 分组 → 每组选保留 → 其余移到回收站。"""
        rows = [r for r in self.con.execute(
            'SELECT id, path, name, COALESCE(rating,0), COALESCE(size,0), COALESCE(dhash,"") '
            'FROM items') if kind_of(r[1]) in ('image', 'raw')]
        if len(rows) < 2:
            messagebox.showinfo('相似图查重', '库里图片少于 2 张，没什么可查的。')
            return

        dlg = SW.Toplevel(self.root)
        dlg.title('相似图查重')
        dlg.geometry('%dx%d+%d+%d' % (z(1180), z(760), self.root.winfo_rootx() + z(60),
                                      self.root.winfo_rooty() + z(50)))
        dlg.configure(bg=BG)
        self.popup(dlg)

        head = SW.Frame(dlg, bg=HEAD)
        head.pack(fill='x')
        SW.Label(head, text='相似图查重', bg=HEAD, fg=FG,
                 font=('Microsoft YaHei', 13, 'bold')).pack(side='left', padx=z(16), pady=z(10))
        stat = SW.Label(head, text='正在计算指纹…', bg=HEAD, fg=DIM,
                        font=('Microsoft YaHei', 9))
        stat.pack(side='left', padx=z(10))

        thr_row = SW.Frame(head, bg=HEAD)
        thr_row.pack(side='right', padx=z(12))
        SW.Label(thr_row, text='相似阈值', bg=HEAD, fg=DIM,
                 font=('Microsoft YaHei', 8)).pack(side='left')
        v_thr = tk.IntVar(value=6)
        sc = tk.Scale(thr_row, from_=2, to=14, orient='horizontal', variable=v_thr,
                      length=z(150), bg=HEAD, fg=FG, highlightthickness=0, troughcolor=LINE,
                      showvalue=True, font=('Microsoft YaHei', 8), bd=0, sliderrelief='flat')
        sc.pack(side='left', padx=z(6))
        SW.Button(thr_row, text='重新分组', command=lambda: regroup(),
                  bg=BTN, fg=BTN_FG, relief='flat', font=('Microsoft YaHei', 9),
                  padx=z(10), pady=z(3), bd=0, cursor='hand2').pack(side='left')

        wrap = SW.Frame(dlg, bg=BG)
        wrap.pack(fill='both', expand=True, padx=z(12), pady=z(8))
        vsb = SW.Scrollbar(wrap, orient='vertical')
        vsb.pack(side='right', fill='y')
        cv = SW.Canvas(wrap, bg=BG, highlightthickness=0, yscrollcommand=vsb.set)
        cv.pack(side='left', fill='both', expand=True)
        vsb.config(command=cv.yview)
        inner = SW.Frame(cv, bg=BG)
        win = cv.create_window((0, 0), window=inner, anchor='nw')
        inner.bind('<Configure>', lambda e: cv.configure(scrollregion=cv.bbox('all')))
        cv.bind('<Configure>', lambda e: cv.itemconfigure(win, width=e.width))

        bar = SW.Frame(dlg, bg=HEAD)
        bar.pack(fill='x', side='bottom')
        state = {'groups': [], 'keep': {}, 'thumbs': {}}

        def work():
            out = []
            for iid, path, name, rating, size, dh in rows:
                if not dh:
                    dh = image_dhash(path)
                out.append((iid, path, name, rating, size, dh))
            return out

        def done(hashed):
            state['rows'] = [r for r in (hashed or []) if r[5]]
            stat.config(text='已算 %d 张图片的指纹' % len(state['rows']))
            regroup()

        def regroup(*_):
            for w in inner.winfo_children():
                w.destroy()
            state['keep'] = {}
            data = state.get('rows') or []
            thr = int(v_thr.get())
            parent = list(range(len(data)))
            rank = [0] * len(data)

            def find(x):
                while parent[x] != x:
                    parent[x] = parent[parent[x]]
                    x = parent[x]
                return x

            def union(a, b):
                ra, rb = find(a), find(b)
                if ra == rb:
                    return
                if rank[ra] < rank[rb]:
                    ra, rb = rb, ra
                parent[rb] = ra
                if rank[ra] == rank[rb]:
                    rank[ra] += 1

            for i in range(len(data)):
                for j in range(i + 1, len(data)):
                    if data[i][1] == data[j][1]:
                        continue
                    if hamming(data[i][5], data[j][5]) <= thr:
                        union(i, j)
            buckets = {}
            for i in range(len(data)):
                buckets.setdefault(find(i), []).append(i)
            groups = [g for g in buckets.values() if len(g) > 1]
            # 传递闭包可能把「A像B、B像C」但「A不像C」的链并成一组：
            # 再按代表图校验一次，离得太远的拆出去，避免误删
            split_groups = []
            for g in groups:
                rep = g[0]
                keep_in = [k for k in g if hamming(data[k][5], data[rep][5]) <= thr]
                if len(keep_in) < len(g):
                    log('dedupe: split %d far members out of a chain group' % (len(g) - len(keep_in)))
                split_groups.append(keep_in)
            groups = [g for g in split_groups if len(g) > 1]
            groups.sort(key=lambda g: -len(g))
            state['groups'] = groups
            if not groups:
                SW.Label(inner, text='没有找到相似图片（可以试试把阈值调大）', bg=BG, fg=DIM,
                         font=('Microsoft YaHei', 10)).pack(pady=z(40))
                return
            stat.config(text='发现 %d 组相似（共 %d 张）' % (len(groups), sum(len(g) for g in groups)))
            for gi, g in enumerate(groups):
                box = SW.Frame(inner, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
                box.pack(fill='x', padx=z(6), pady=z(6))
                SW.Label(box, text='第 %d 组 · %d 张' % (gi + 1, len(g)), bg=PANEL, fg=DIM,
                         font=('Microsoft YaHei', 9)).pack(anchor='w', padx=z(10), pady=(z(6), 0))
                trow = SW.Frame(box, bg=PANEL)
                trow.pack(fill='x', padx=z(8), pady=z(6))
                # 默认保留：评分最高 → 文件最大
                best = max(g, key=lambda k: (data[k][3], data[k][4]))
                for k in g:
                    iid, path, name, rating, size, dh = data[k]
                    cell = SW.Frame(trow, bg=PANEL, highlightthickness=2,
                                    highlightbackground=LINE)
                    cell.pack(side='left', padx=z(6))
                    ph = SW.Label(cell, text='…', bg='#05070a', fg=DIM,
                                  font=('Microsoft YaHei', 8), width=22, height=8)
                    ph.pack(padx=z(4), pady=(z(4), 0))
                    self._thumb_pool(path, lambda t, h=ph: self._grid_thumb(h, t, 160, 100),
                                     z(160), z(100))
                    info = '%s\n%s星级 %d · %.1fMB' % (name[:20], '★' * (rating or 0),
                                                       rating or 0, (size or 0) / 1048576)
                    SW.Label(cell, text=info, bg=PANEL, fg=BTN_FG, justify='left',
                             font=('Microsoft YaHei', 7)).pack(anchor='w', padx=z(4))
                    state['keep'][iid] = (k == best)
                    btn = SW.Button(cell, text='保留' if k == best else '回收站',
                                    bg=ACCENT if k == best else BTN,
                                    fg='white' if k == best else '#f0b429',
                                    relief='flat', font=('Microsoft YaHei', 8),
                                    padx=z(10), pady=z(2), bd=0, cursor='hand2')
                    btn.pack(pady=(z(2), z(6)))

                    def toggle(_iid=iid, _b=btn):
                        state['keep'][_iid] = not state['keep'].get(_iid, False)
                        on = state['keep'][_iid]
                        _b.config(text='保留' if on else '回收站',
                                  bg=ACCENT if on else BTN,
                                  fg='white' if on else '#f0b429')
                        refresh_del()
                    btn.config(command=toggle)

        def refresh_del(*_):
            n = sum(1 for v in state['keep'].values() if not v)
            del_btn.config(text='把勾选的 %d 张移到回收站…' % n if n else '没有要处理的图片')

        def do_delete():
            victims = [iid for iid, keep in state['keep'].items() if not keep]
            if not victims:
                return
            paths = []
            for iid in victims:
                r = self.con.execute('SELECT path, name FROM items WHERE id=?', (iid,)).fetchone()
                if r:
                    paths.append((iid, r[0], r[1]))
            total = 0
            for _iid, p, _n in paths:
                try:
                    total += os.path.getsize(p)
                except Exception:
                    pass
            if not messagebox.askyesno(
                    '移入回收站',
                    '把 %d 张图片移到回收站（%.1f MB）？\n\n'
                    '· 回收站里可以还原，不是永久删除\n'
                    '· 这些记录也会从素材库里移除（可 Ctrl+Z 恢复记录）'
                    % (len(paths), total / 1048576), parent=dlg):
                return
            snaps = []
            for iid, _p, _n in paths:
                sn = self._snapshot_row(iid)
                if sn:
                    snaps.append(('__restore__', sn[0], sn[1]))
            # 有真回收站的盘走回收站；没有的（U盘/内存卡/网络盘）挪进同盘「素材库回收站」文件夹
            no_bin = [(i, p, n) for i, p, n in paths if not drive_has_recycle_bin(p)]
            to_bin = [(i, p, n) for i, p, n in paths if drive_has_recycle_bin(p)]
            moved, failed, aborted = recycle_files([p for _i, p, _n in to_bin]) if to_bin else ([], [], False)
            moved_set = set(moved)
            done_ids = [i for i, p, _n in to_bin if p in moved_set]
            moved_bin = []
            if no_bin:
                _dirs = sorted(set(drive_of(p) + '\\素材库回收站' for _i, p, _n in no_bin))
                _ask = ('其中有 %d 张所在的盘没有回收站（U盘 / 内存卡 / 网络盘）。\n\n'
                        '要不要把它们挪到同盘的「素材库回收站」文件夹？\n'
                        '· 文件还在盘上，拖回去就能还原，不是删掉\n'
                        '· 选「否」就一张都不动\n\n位置：\n%s') % (len(no_bin), '\n'.join(_dirs))
                if messagebox.askyesno('这个盘没有回收站', _ask, parent=dlg):
                    moved_bin, _bad_bin = fake_bin_move([p for _i, p, _n in no_bin])
                    failed = list(failed) + list(_bad_bin)
                    _mb = set(moved_bin)
                    done_ids += [i for i, p, _n in no_bin if p in _mb]
            if done_ids:
                self.con.executemany('DELETE FROM items WHERE id=?', [(i,) for i in done_ids])
                self.con.commit()
                if snaps:
                    self._push_undo('相似图清理', snaps)
            kept = len(failed) + (len(no_bin) - len(moved_bin))
            if moved_bin:
                parts = ['%d 张进了回收站' % (len(done_ids) - len(moved_bin)),
                         '%d 张挪进了「素材库回收站」文件夹' % len(moved_bin)]
            else:
                parts = ['已把 %d 张移到回收站' % len(done_ids)]
            if kept:
                parts.append('%d 张没处理' % kept)
            self._hint('，'.join(parts) + ('（Ctrl+Z 只能恢复记录，文件在回收站里）' if done_ids else ''))
            if kept:
                msg = []
                if no_bin and not moved_bin:
                    msg.append('这些文件所在的盘没有回收站（U盘/内存卡/网络盘），'
                               '你没有同意挪进「素材库回收站」，所以程序没动它们，记录也保留：\n\n%s'
                               % '\n'.join(os.path.basename(n) for _i, _p, n in no_bin[:8]))
                if failed:
                    msg.append('这些文件没能移到回收站（可能被占用）：\n%s'
                               % '\n'.join(os.path.basename(p) for p in failed[:8]))
                if aborted:
                    msg.append('回收站操作被中止。')
                messagebox.showwarning('部分未处理', '\n\n'.join(msg), parent=dlg)
            dlg.destroy()
            try:
                self.load_items()
            except Exception:
                pass

        def keep_all_best():
            for g in state['groups']:
                data = state.get('rows') or []
                best = max(g, key=lambda k: (data[k][3], data[k][4]))
                for k in g:
                    state['keep'][data[k][0]] = (k == best)
            regroup_ui_only()

        def regroup_ui_only():
            # 重新套一遍按钮状态：简单起见直接重建
            regroup()

        SW.Button(bar, text='关闭', command=dlg.destroy, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=z(14), pady=z(5), bd=0).pack(
            side='left', padx=z(12), pady=z(8))
        SW.Button(bar, text='每组保留评分最高', command=keep_all_best, bg=BTN, fg=BTN_FG,
                  relief='flat', font=('Microsoft YaHei', 9), padx=z(12), pady=z(5), bd=0).pack(
            side='left', pady=z(8))
        del_btn = SW.Button(bar, text='没有要处理的图片', command=do_delete, bg='#9e6a03',
                            fg='white', relief='flat', font=('Microsoft YaHei', 10),
                            padx=z(16), pady=z(5), bd=0, cursor='hand2')
        del_btn.pack(side='right', padx=z(12), pady=z(8))
        refresh_del()
        self.async_do(work, done)

    def open_appearance(self):
        """外观：预设主题 / 自定义颜色 / 圆角 / 卡片大小。改完重启生效。"""
        dlg = SW.Toplevel(self.root)
        dlg.title('外观设置')
        dlg.geometry('%dx%d+%d+%d' % (z(660), z(600), self.root.winfo_rootx() + z(200),
                                      self.root.winfo_rooty() + z(120)))
        dlg.configure(bg=BG)
        self.popup(dlg)
        cur = dict(THEME)
        state = {'preset': cur.get('preset') or 'dark'}

        SW.Label(dlg, text='外观', bg=BG, fg=FG, font=('Microsoft YaHei', 12, 'bold')).pack(
            anchor='w', padx=16, pady=(14, 4))
        SW.Label(dlg, text='预设主题（选一个，或自己改下面的颜色）', bg=BG, fg=DIM,
                 font=('Microsoft YaHei', 8)).pack(anchor='w', padx=16)

        prow = SW.Frame(dlg, bg=BG)
        prow.pack(fill='x', padx=16, pady=(6, 10))
        preset_chips = {}
        for key, p in THEME_PRESETS.items():
            c = SW.Label(prow, text=p['name'], bg=BTN, fg=BTN_FG,
                         font=('Microsoft YaHei', 9), padx=10, pady=3, cursor='hand2')
            c.pack(side='left', padx=4)
            preset_chips[key] = c

            def pick(k=key):
                state['preset'] = k
                cur.update({kk: vv for kk, vv in THEME_PRESETS[k].items() if kk != 'name'})
                cur['preset'] = k
                paint_chips()
                refresh_entries()
            c.bind('<Button-1>', lambda e, f=pick: f())

        def paint_chips():
            for k, c in preset_chips.items():
                on = (k == state['preset'])
                c.config(bg=ACCENT if on else BTN, fg='white' if on else BTN_FG)

        form = SW.Frame(dlg, bg=BG)
        form.pack(fill='x', padx=16)
        entries = {}

        def color_row(label, key):
            r = SW.Frame(form, bg=BG)
            r.pack(fill='x', pady=3)
            SW.Label(r, text=label, bg=BG, fg=DIM, font=('Microsoft YaHei', 9), width=8,
                     anchor='w').pack(side='left')
            e = SW.Entry(r, bg=HEAD, fg=FG, relief='flat', highlightthickness=1,
                         highlightbackground=LINE, font=('Microsoft YaHei', 9))
            e.pack(side='left', fill='x', expand=True, ipady=3)
            entries[key] = e
            sw = SW.Label(r, text='　', bg=cur.get(key, '#000000'), width=4)
            sw.pack(side='left', padx=(6, 0))
            entries['sw_' + key] = sw

            def choose():
                from tkinter import colorchooser
                c = colorchooser.askcolor(color=e.get() or '#000000', parent=dlg)[1]
                if c:
                    e.delete(0, 'end')
                    e.insert(0, c)
                    sw.config(bg=c)
            SW.Button(r, text='选…', command=choose, bg=BTN, fg=BTN_FG, relief='flat',
                      font=('Microsoft YaHei', 8), padx=8, bd=0).pack(side='left', padx=4)
            e.bind('<KeyRelease>', lambda ev, k=key: entries['sw_' + k].config(
                bg=e.get() or '#000000'))

        color_row('背景', 'bg')
        color_row('卡片', 'panel')
        color_row('描边', 'line')
        color_row('文字', 'fg')
        color_row('次要字', 'dim')
        color_row('主色', 'accent')
        color_row('顶栏', 'head')

        optrow = SW.Frame(dlg, bg=BG)
        optrow.pack(fill='x', padx=16, pady=(10, 0))
        SW.Label(optrow, text='圆角', bg=BG, fg=DIM, font=('Microsoft YaHei', 9)).pack(side='left')
        e_radius = SW.Entry(optrow, bg=HEAD, fg=FG, relief='flat', width=5,
                            highlightthickness=1, highlightbackground=LINE,
                            font=('Microsoft YaHei', 9))
        e_radius.pack(side='left', padx=6, ipady=3)
        SW.Label(optrow, text='（0=方角，14=像手机 App）', bg=BG, fg=DIM,
                 font=('Microsoft YaHei', 7)).pack(side='left')
        v_tags = tk.BooleanVar(value=bool(SHOW_TAGS))
        SW.Checkbutton(optrow, text='卡片显示标签', variable=v_tags, bg=BG, fg=BTN_FG,
                       selectcolor=LINE, activebackground=BG, bd=0,
                       highlightthickness=0).pack(side='right')

        def refresh_entries():
            for k in ('bg', 'panel', 'line', 'fg', 'dim', 'accent', 'head'):
                e = entries.get(k)
                if not e:
                    continue
                e.delete(0, 'end')
                e.insert(0, cur.get(k, ''))
                entries.get('sw_' + k, None) and entries['sw_' + k].config(bg=cur.get(k, '#000'))
            e_radius.delete(0, 'end')
            e_radius.insert(0, str(cur.get('radius') or 0))
            v_tags.set(bool(cur.get('show_tags', 1)))

        bar = SW.Frame(dlg, bg=BG)
        bar.pack(fill='x', padx=16, pady=(16, 12))

        def save():
            t = {'preset': state['preset']}
            bad = []
            for k in ('bg', 'panel', 'line', 'fg', 'dim', 'accent', 'head'):
                v = entries[k].get().strip()
                if not v:
                    v = THEME_PRESETS['dark'][k]
                if not valid_color(v):
                    bad.append((k, v))
                    continue
                t[k] = v
            if bad:
                messagebox.showerror(
                    '外观', '这些颜色格式不对，没有保存：\n\n%s\n\n'
                            '要写成 #RRGGBB，比如 #1f6feb。' %
                    '\n'.join('%s = %s' % (k, v) for k, v in bad), parent=dlg)
                return
            try:
                t['radius'] = max(0, int(e_radius.get().strip() or '0'))
            except Exception:
                t['radius'] = 0
            t['show_tags'] = 1 if v_tags.get() else 0
            t['scale'] = cur.get('scale', 1.0)
            if save_theme(t):
                messagebox.showinfo('外观', '已保存。\n\n重启程序后生效。', parent=dlg)
                dlg.destroy()
            else:
                messagebox.showerror('外观', '保存失败，看 app.log。', parent=dlg)

        SW.Button(bar, text='保存（重启生效）', command=save, bg='#238636', fg='white',
                  relief='flat', font=('Microsoft YaHei', 10), padx=16, pady=5, bd=0).pack(side='right')
        SW.Button(bar, text='取消', command=dlg.destroy, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=14, pady=5, bd=0).pack(side='right', padx=8)
        refresh_entries()
        paint_chips()

    def refresh_camera_meta(self):
        """对当前结果的每条重新读一遍机内元数据；机内评分会覆盖库评分。"""
        rows = list(self.items)
        if not rows:
            messagebox.showinfo('相机信息', '当前没有素材。')
            return
        if not messagebox.askyesno(
                '相机信息',
                '重新读取 %d 条素材的相机信息？\n\n注意：机内评分会**覆盖**库里已有的评分。' % len(rows)):
            return
        pairs = [(r[0], r[1]) for r in rows]

        def work():
            # 读文件很慢（RAW 要扫 3MB），必须放子线程
            return [(iid, camera_meta(path)) for iid, path in pairs]

        def done(found):
            got_r = got_c = 0
            undo = []
            for iid, cam in (found or []):
                if not (cam['rating'] or cam['model'] or cam['label']):
                    continue
                try:
                    if cam['rating'] > 0:
                        old = self.con.execute(
                            'SELECT COALESCE(rating,0), COALESCE(cam_rating,0), '
                            'COALESCE(cam_label,""), COALESCE(camera,"") FROM items WHERE id=?',
                            (iid,)).fetchone()
                        if old:
                            undo.append((iid, 'rating', int(old[0] or 0)))
                            undo.append((iid, 'cam_rating', int(old[1] or 0)))
                            undo.append((iid, 'cam_label', old[2] or ''))
                            undo.append((iid, 'camera', old[3] or ''))
                        self.con.execute('UPDATE items SET cam_rating=?, rating=?, cam_label=?, '
                                         'camera=? WHERE id=?',
                                         (cam['rating'], cam['rating'], cam['label'],
                                          cam['model'], iid))
                        got_r += 1
                    else:
                        self.con.execute('UPDATE items SET cam_label=?, camera=? WHERE id=?',
                                         (cam['label'], cam['model'], iid))
                    if cam['model']:
                        got_c += 1
                except Exception as e:
                    log('refresh cam err %s' % e)
            self.con.commit()
            if undo:
                self._push_undo('机内评分覆盖', undo)   # 覆盖也能 Ctrl+Z 找回来
            self._hint('读到评分 %d 条 / 相机型号 %d 条' % (got_r, got_c))
            self.load_items()

        self._hint('正在后台读取相机信息（%d 条）…' % len(pairs))
        self.async_do(work, done)

    def open_batch_rename(self):
        """把当前筛选结果（或选中的）按模板批量改名，先预览再执行。"""
        rows = [r for r in self.items if (not self.selected or r[0] in self.selected)]
        if not rows:
            messagebox.showinfo('批量重命名', '当前没有素材。')
            return
        dlg = SW.Toplevel(self.root)
        dlg.title('批量重命名')
        dlg.geometry('%dx%d+%d+%d' % (z(880), z(620), self.root.winfo_rootx() + z(120),
                                      self.root.winfo_rooty() + z(80)))
        dlg.configure(bg=BG)
        self.popup(dlg)
        SW.Label(dlg, text='批量重命名（%d 条）' % len(rows), bg=BG, fg=FG,
                 font=('Microsoft YaHei', 12, 'bold')).pack(anchor='w', padx=16, pady=(14, 2))
        SW.Label(dlg, text=self.RENAME_TOKEN_HINT, bg=BG, fg=DIM,
                 font=('Microsoft YaHei', 8)).pack(anchor='w', padx=16)

        trow = SW.Frame(dlg, bg=BG)
        trow.pack(fill='x', padx=16, pady=(10, 4))
        SW.Label(trow, text='模板', bg=BG, fg=DIM, font=('Microsoft YaHei', 9)).pack(side='left')
        e_tpl = SW.Entry(trow, bg=HEAD, fg=FG, insertbackground=FG, relief='flat',
                         highlightthickness=1, highlightbackground=LINE,
                         font=('Microsoft YaHei', 10))
        e_tpl.pack(side='left', fill='x', expand=True, padx=(8, 8), ipady=4)
        e_tpl.insert(0, '{项目}_{日期}_{序号}')
        SW.Label(trow, text='起始', bg=BG, fg=DIM, font=('Microsoft YaHei', 9)).pack(side='left')
        e_start = SW.Entry(trow, bg=HEAD, fg=FG, relief='flat', width=6,
                           highlightthickness=1, highlightbackground=LINE,
                           font=('Microsoft YaHei', 10))
        e_start.pack(side='left', padx=(4, 8), ipady=4)
        e_start.insert(0, '1')
        SW.Label(trow, text='位数', bg=BG, fg=DIM, font=('Microsoft YaHei', 9)).pack(side='left')
        e_pad = SW.Entry(trow, bg=HEAD, fg=FG, relief='flat', width=4,
                         highlightthickness=1, highlightbackground=LINE,
                         font=('Microsoft YaHei', 10))
        e_pad.pack(side='left', padx=(4, 0), ipady=4)
        e_pad.insert(0, '3')

        lb = tk.Listbox(dlg, bg=BG, fg=FG, selectbackground=ACCENT, bd=0,
                        font=('Microsoft YaHei', 9), highlightthickness=1,
                        highlightbackground=LINE)
        lb.pack(fill='both', expand=True, padx=16, pady=(6, 4))

        def refresh(*_):
            try:
                tpl = e_tpl.get().strip() or '{原名}'
                start = int(e_start.get().strip() or '1')
                pad = max(1, int(e_pad.get().strip() or '3'))
            except Exception:
                return
            plans = self._rename_preview(rows, tpl, start, pad)
            lb.delete(0, 'end')
            for _iid, old, dst, conflict in plans:
                mark = '  ⚠ 已存在' if conflict else ''
                lb.insert('end', '%s  →  %s%s' % (os.path.basename(old),
                                                  os.path.basename(dst), mark))
            state['plans'] = plans
            bad = sum(1 for p in plans if p[3])
            do_btn.config(text=('开始改名（跳过 %d 个冲突）' % bad) if bad else '开始改名')

        for w in (e_tpl, e_start, e_pad):
            w.bind('<KeyRelease>', refresh)

        state = {'plans': []}
        bar = SW.Frame(dlg, bg=BG)
        bar.pack(fill='x', padx=16, pady=(0, 12))

        def do_rename():
            plans = state.get('plans') or []
            if not plans:
                return
            if not messagebox.askyesno('批量重命名',
                                       '将重命名 %d 个文件，冲突的会跳过。继续吗？'
                                       % sum(1 for p in plans if not p[3])):
                return
            okn = skip = err = 0
            undo_rows = []
            for iid, old, dst, conflict in plans:
                if conflict:
                    skip += 1
                    continue
                renamed = False
                try:
                    os.rename(old, dst)
                    renamed = True
                    self.con.execute('UPDATE items SET path=?, name=?, touched=? WHERE id=?',
                                     (os.path.abspath(dst), os.path.basename(dst), time.time(), iid))
                    undo_rows.append((old, dst))
                    okn += 1
                except Exception as e:
                    err += 1
                    log('rename err %s -> %s: %s' % (old, dst, e))
                    if renamed:
                        # 文件已经改名、库没更新：改回去，别留下「文件不存在」的记录
                        try:
                            os.rename(dst, old)
                            self.con.rollback()
                        except Exception as e2:
                            log('rename rollback failed %s: %s' % (dst, e2))
            self.con.commit()
            self._last_rename_batch = undo_rows
            try:
                with open(os.path.join(APP_DIR, 'rename_undo.json'), 'w', encoding='utf-8') as fh:
                    json.dump(undo_rows, fh, ensure_ascii=False)
            except Exception as e:
                log('save rename undo err %s' % e)
            self._hint('重命名 %d 条，跳过 %d，失败 %d（工具菜单可撤销）' % (okn, skip, err))
            dlg.destroy()
            self.load_items()

        do_btn = SW.Button(bar, text='开始改名', command=do_rename, bg='#238636', fg='white',
                           relief='flat', font=('Microsoft YaHei', 10), padx=18, pady=5, bd=0,
                           cursor='hand2')
        do_btn.pack(side='right')
        SW.Button(bar, text='关闭', command=dlg.destroy, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=14, pady=5, bd=0).pack(side='right', padx=8)
        refresh()

    def undo_last_rename(self):
        rows = getattr(self, '_last_rename_batch', []) or []
        if not rows:
            try:
                p = os.path.join(APP_DIR, 'rename_undo.json')
                if os.path.exists(p):
                    with open(p, encoding='utf-8') as fh:
                        rows = json.load(fh) or []
            except Exception as e:
                log('load rename undo err %s' % e)
        if not rows:
            messagebox.showinfo('撤销重命名', '没有可撤销的重命名。')
            return
        back = 0
        for new, old in [(r[1], r[0]) for r in rows]:
            try:
                if os.path.exists(new) and not os.path.exists(old):
                    os.rename(new, old)
                    name = os.path.basename(old)
                    self.con.execute('UPDATE items SET path=?, name=? WHERE path=?',
                                     (os.path.abspath(old), name, os.path.abspath(new)))
                    back += 1
            except Exception as e:
                log('undo rename err %s' % e)
        self.con.commit()
        self._last_rename_batch = []
        try:
            os.remove(os.path.join(APP_DIR, 'rename_undo.json'))
        except Exception:
            pass
        self._hint('已撤销 %d 条重命名' % back)
        self.load_items()

    def _filters_state(self):
        return {'res': self.res_filter, 'rating': self.rating_filter,
                'tags': dict(self.tag_filter), 'kw': self.kw,
                'cam': getattr(self, 'cam_filter', ''), 'cs': getattr(self, 'cs_filter', ''),
                'kind': getattr(self, 'kind_filter', ''), 'all': bool(self.search_all)}

    def save_filter_set(self):
        """把当前筛选组合存成「集合」，以后一键切回。"""
        st = self._filters_state()
        if not (st['res'] or st['rating'] or st['tags'] or st['kw'] or st['kind']
                or st['cam'] or st['cs']):
            messagebox.showinfo('筛选集合', '当前没有任何筛选条件，先选几个再保存。')
            return
        name = simpledialog.askstring('保存筛选集合', '给这组筛选起个名字（如「待剪的4K航拍」）',
                                      parent=self.root)
        if not name:
            return
        try:
            sets = json.loads(self.get_setting('filter_sets', '{}') or '{}')
        except Exception:
            sets = {}
        sets[name] = st
        self.set_setting('filter_sets', json.dumps(sets, ensure_ascii=False))
        self._hint('已保存筛选集合：%s' % name)
        self._refresh_set_menu()

    def apply_filter_set(self, name):
        try:
            sets = json.loads(self.get_setting('filter_sets', '{}') or '{}')
        except Exception:
            sets = {}
        st = sets.get(name)
        if not st:
            return
        self.res_filter = st.get('res', '')
        self.rating_filter = st.get('rating', '')
        self.cam_filter = st.get('cam', '')
        self.cs_filter = st.get('cs', '')
        self.tag_filter = dict(st.get('tags') or {})
        self.kind_filter = st.get('kind', '')
        self.search_all = bool(st.get('all'))
        self.kw = st.get('kw', '')
        try:
            self.search.delete(0, 'end')
            if self.kw:
                self.search.insert(0, self.kw)
                self.search.config(fg=FG)
                self._ph_on = False
        except Exception:
            pass
        self.set_res(self.res_filter, refresh=False)
        self.set_rating_filter(self.rating_filter, refresh=False)
        self.set_cam(self.cam_filter, refresh=False)
        self.set_cs(self.cs_filter, refresh=False)
        if hasattr(self, 'set_kind'):
            self.set_kind(self.kind_filter, refresh=False)
        self.render_tagbar()
        self.load_items()
        self._hint('已套用筛选集合：%s' % name)

    def _refresh_set_menu(self):
        try:
            sets = list((json.loads(self.get_setting('filter_sets', '{}') or '{}')).keys())
        except Exception:
            sets = []
        m = getattr(self, '_set_menu', None)
        if m is None:
            return
        m.delete(0, 'end')
        if not sets:
            m.add_command(label='（还没有保存过）', state='disabled')
        for name in sets:
            m.add_command(label=name, command=lambda n=name: self.apply_filter_set(n))
        m.add_separator()
        m.add_command(label='保存当前筛选为集合…', command=self.save_filter_set)
        m.add_command(label='删除某个集合…', command=self._del_filter_set)

    def _del_filter_set(self):
        try:
            sets = json.loads(self.get_setting('filter_sets', '{}') or '{}')
        except Exception:
            sets = {}
        if not sets:
            return
        dlg = SW.Toplevel(self.root)
        dlg.title('删除筛选集合')
        dlg.geometry('%dx%d+%d+%d' % (z(420), z(320), self.root.winfo_rootx() + z(240),
                                      self.root.winfo_rooty() + z(200)))
        dlg.configure(bg=BG)
        self.popup(dlg)
        lb = tk.Listbox(dlg, bg=BG, fg=FG, selectbackground=ACCENT, bd=0,
                        font=('Microsoft YaHei', 10))
        lb.pack(fill='both', expand=True, padx=12, pady=12)
        for k in sets:
            lb.insert('end', k)

        def do_del():
            sel = lb.curselection()
            if not sel:
                return
            name = lb.get(sel[0])
            sets.pop(name, None)
            self.set_setting('filter_sets', json.dumps(sets, ensure_ascii=False))
            self._refresh_set_menu()
            dlg.destroy()

        SW.Button(dlg, text='删除选中', command=do_del, bg='#8b2c2c', fg='white', relief='flat',
                  font=('Microsoft YaHei', 9), padx=14, pady=4, bd=0).pack(pady=(0, 12))

    def paste_import(self, ev=None):
        """从剪贴板取「资源管理器里复制的文件/文件夹」直接导入（拖拽的替代方案）。"""
        try:
            import ctypes
            from ctypes import wintypes
            u = ctypes.windll.user32
            k = ctypes.windll.kernel32
            CF_HDROP = 15
            if not u.OpenClipboard(None):
                return
            try:
                if not u.IsClipboardFormatAvailable(CF_HDROP):
                    messagebox.showinfo('粘贴导入', '剪贴板里没有文件。\n先在资源管理器里复制文件或文件夹。')
                    return
                h = u.GetClipboardData(CF_HDROP)
                if not h:
                    return
                n = u.DragQueryFileW(h, 0xFFFFFFFF, None, 0)
                paths = []
                buf = ctypes.create_unicode_buffer(32768)
                for i in range(n):
                    if u.DragQueryFileW(h, i, buf, 32768):
                        paths.append(buf.value)
            finally:
                u.CloseClipboard()
        except Exception as e:
            log('paste import err %s' % e)
            messagebox.showerror('粘贴导入', '读取剪贴板失败：%s' % e)
            return
        if not paths:
            return
        self._import_paths(paths)

    def _import_paths(self, paths):
        """把一批路径（文件或目录）变成导入候选：目录递归扫媒体文件。"""
        cands = []
        for p in paths:
            p = os.path.abspath(p)
            if os.path.isdir(p):
                root_name = os.path.basename(p.rstrip('\\/'))
                for base, _, files in os.walk(p):
                    for f in files:
                        if is_junk_name(f) or not f.lower().endswith(MEDIA_EXT):
                            continue
                        fp = os.path.abspath(os.path.join(base, f))
                        rel = os.path.relpath(fp, p).split(os.sep)
                        proj = rel[0] if len(rel) >= 3 else (rel[0] if len(rel) == 2 else root_name)
                        grp = rel[1] if len(rel) >= 3 else ''
                        proj = re.sub(r'^\d+_', '', proj).split('_')[0]
                        grp = re.sub(r'^\d+_', '', grp).split('_')[0] if grp else ''
                        cands.append((fp, proj, grp))
            elif os.path.isfile(p) and p.lower().endswith(MEDIA_EXT):
                cands.append((p, os.path.basename(os.path.dirname(p)) or '未分类', ''))
        if not cands:
            messagebox.showinfo('粘贴导入', '这些路径里没有可导入的媒体文件。')
            return
        seen = set()
        uniq = []
        for c in cands:
            if c[0] in seen:
                continue
            seen.add(c[0])
            uniq.append(c)
        self.import_batch(uniq, '粘贴导入')

    def clear_filters(self):
        self.res_filter = ''
        self.rating_filter = ''
        self.tag_filter = {}
        self.kw = ''
        self._ph_on = False
        self.search.delete(0, 'end')
        self.search.config(fg=FG)
        self.set_res('', refresh=False)
        self.set_rating_filter('', refresh=False)
        self.set_cam('', refresh=False)
        self.set_cs('', refresh=False)
        self.render_tagbar()
        self.load_items()

    def render_card(self, parent, idx, cols, title, meta, badge, dur_text, cover, on_click, on_right=None,
                    selected=False, tags='', fps_text='', rating=0, offline=False, focus=False,
                    vol_bad=False, preview=None, drag_idx=None, on_dbl=None):
        border = '#58a6ff' if focus else (ACCENT if selected else LINE)
        if CARD_RADIUS > 0:
            card = SW.Frame(parent, bg=BG, highlightthickness=0,
                            width=CARD_W + 10, height=CARD_H + 74, cursor='hand2')
            _rc = rounded_card_image(z(CARD_W + 10) if callable(z) else CARD_W + 10,
                                     z(CARD_H + 74) if callable(z) else CARD_H + 74,
                                     z(CARD_RADIUS) if callable(z) else CARD_RADIUS, PANEL, border)
            host = SW.Frame(card, bg=PANEL)
            host.place(x=8, y=8, width=CARD_W - 4, height=CARD_H + 60)
            if _rc:
                try:
                    _img = self._photo_cached(_rc)
                    _bg = tk.Label(card, image=_img, bd=0, bg=BG)
                    _bg.image = _img
                    _bg.place(x=0, y=0, relwidth=1, relheight=1)
                    _bg.lower()          # 底图必须压在最下面，否则盖住卡片内容
                except Exception as e:
                    log('card bg err %s' % e)
        else:
            card = SW.Frame(parent, bg=PANEL, highlightthickness=2, highlightbackground=border,
                            width=CARD_W + 10, height=CARD_H + 74, cursor='hand2')
            host = card
        card.grid(row=idx // cols, column=idx % cols, padx=10, pady=10)
        card.grid_propagate(False)

        holder = SW.Label(host, text='载入中…', bg='#05070a', fg=DIM, font=('Microsoft YaHei', 9))
        holder.place(x=5, y=5, width=CARD_W, height=CARD_H)
        if offline:
            holder.config(text='%s 未连接\n（插上磁盘即可预览）' % drive_of(cover), bg='#0c1015',
                          fg=DIM, font=('Microsoft YaHei', 9))
            SW.Label(host, text='%s 缺盘' % drive_of(cover), bg='#3d2b12', fg='#f0b429',
                     font=('Microsoft YaHei', 8, 'bold')).place(x=8, y=11, width=70, height=20)
        else:
            self._pending_thumbs.append((cover, holder, None, z(CARD_W), z(CARD_H)))

        kind = kind_of(cover)
        if kind in ('image', 'raw'):
            label = ('RAW+JPG' if (kind == 'raw' and paired_jpg(cover)) else
                     ('RAW' if kind == 'raw' else '图片'))
            bgc = '#3d2b12' if kind == 'raw' else '#1f2a36'
            fgc = '#f0b429' if kind == 'raw' else '#9fd0ff'
            SW.Label(host, text=label, bg=bgc, fg=fgc,
                     font=('Microsoft YaHei', 7, 'bold')).place(x=8, y=11, width=64, height=20)
        if vol_bad:
            SW.Label(host, text='盘符已换', bg='#4a1d1d', fg='#ff7b72',
                     font=('Microsoft YaHei', 8, 'bold')).place(x=8, y=CARD_H - 25, width=62, height=20)
        if badge:
            SW.Label(host, text=badge, bg=BADGE, fg=FG, font=('Microsoft YaHei', 8, 'bold')).place(
                x=CARD_W - 52, y=11, width=46, height=20)
        if fps_text:
            SW.Label(host, text=fps_text, bg=BADGE, fg=ACCENT, font=('Microsoft YaHei', 8)).place(
                x=(90 if offline else 10), y=11, width=58, height=20)
        if dur_text:
            SW.Label(host, text=dur_text, bg='#000', fg='#fff', font=('Microsoft YaHei', 8)).place(
                x=CARD_W - 52, y=CARD_H - 25, width=46, height=20)
        SW.Label(host, text=title[:40], bg=PANEL, fg=(FG if not offline else DIM),
                 font=('Microsoft YaHei', 9), anchor='w').place(x=8, y=CARD_H + 9)
        SW.Label(host, text=meta, bg=PANEL, fg=DIM, font=('Microsoft YaHei', 8), anchor='w').place(x=8, y=CARD_H + 32)
        tag_lbl = SW.Label(host, text='', bg=PANEL, fg=TAG_FG,
                           font=('Microsoft YaHei', 8), anchor='w')
        if tags and SHOW_TAGS:
            tag_lbl.config(text=' '.join('#' + t.strip() for t in tags.replace('，', ',').split(',')
                                         if t.strip())[:40])
        tag_lbl.place(x=8, y=CARD_H + 50, width=CARD_W - 60)
        star_lbl = SW.Label(host, text=('★' * rating + '☆' * (5 - rating)) if rating else '',
                            bg=PANEL, fg='#f2cc60', font=('Microsoft YaHei', 8), anchor='e')
        star_lbl.place(x=CARD_W - 66, y=CARD_H + 50, width=60)

        card.tag_lbl = tag_lbl
        card.star_lbl = star_lbl
        card.row = None
        card.card_idx = drag_idx
        card.drag_key = None

        if drag_idx is None:
            for w in (card, host, *host.winfo_children()):
                w.bind('<Button-1>', on_click)
                if on_dbl:
                    w.bind('<Double-Button-1>', on_dbl)
                if on_right:
                    w.bind('<Button-3>', on_right)
        else:
            for w in (card, host, *host.winfo_children()):
                w.bind('<Button-1>', self._drag_begin)
                w.bind('<B1-Motion>', self._drag_move)
                w.bind('<ButtonRelease-1>', self._drag_end)
                if on_dbl:
                    w.bind('<Double-Button-1>', on_dbl)
                if on_right:
                    w.bind('<Button-3>', on_right)
            card.on_click_ref = on_click
        if preview:
            for w in (card, host, *host.winfo_children()):
                w.bind('<Enter>', lambda e, p=preview: self._hover_in(p))
                w.bind('<Leave>', self._hover_leave)
        return card

    # ---------- 悬浮预览 ----------
    def _hover_in(self, path):
        self._hover_cancel()
        if getattr(self, '_hover_hide_job', None):
            try:
                self.root.after_cancel(self._hover_hide_job)
            except Exception:
                pass
            self._hover_hide_job = None
        self._hover_path = path
        self._hover_job = self.root.after(420, lambda: self._hover_show(path))

    def _hover_leave(self, ev=None):
        """离开卡片 150ms 后收起；期间移进同一张卡的子控件会取消收起。"""
        self._hover_cancel()
        if getattr(self, '_hover_hide_job', None):
            try:
                self.root.after_cancel(self._hover_hide_job)
            except Exception:
                pass
        self._hover_hide_job = self.root.after(150, self._hover_hide)

    def _hover_cancel(self):
        if getattr(self, '_hover_job', None):
            try:
                self.root.after_cancel(self._hover_job)
            except Exception:
                pass
            self._hover_job = None

    def _hover_show(self, path, x=None, y=None):
        self._hover_job = None
        try:
            if not path or not os.path.exists(path):
                return
            if x is None:
                x = self.root.winfo_pointerx()
            if y is None:
                y = self.root.winfo_pointery()
            win = getattr(self, '_hover_win', None)
            if win is None or not win.winfo_exists():
                win = tk.Toplevel(self.root)
                win.overrideredirect(True)
                win.attributes('-topmost', True)
                lb = tk.Label(win, bg='#0b0f14', fg='#e6edf3', bd=1, relief='solid')
                lb.pack()
                self._hover_win = win
                self._hover_lbl = lb
            # 双击预览大图 = 进详情并直接播放
            self._hover_lbl.bind('<Double-Button-1>',
                                 lambda e, p=path: self._open_play_from_hover(p))
            if not self.is_visible_still(path):
                return

            def done(p2):
                if not self._hover_path or self._hover_path != path:
                    return
                if not p2 or not os.path.exists(p2):
                    return
                try:
                    from PIL import Image, ImageTk
                    with Image.open(p2) as im0:
                        im1 = im0.convert('RGB')
                        im1.thumbnail((z(520), z(520)))
                        photo = ImageTk.PhotoImage(im1)
                except Exception as ex2:
                    cbexc(ex2)
                    return
                self._hover_img = photo
                self._hover_lbl.config(image=photo)
                self._place_hover(self._hover_win, x, y)

            self.async_do(lambda: thumb(path, wid=z(760)), done)
        except Exception as ex:
            cbexc(ex)

    def _open_play_from_hover(self, path):
        """双击悬浮预览：进详情页并立刻开始播放。"""
        try:
            row = self.con.execute('SELECT * FROM items WHERE path=? LIMIT 1', (path,)).fetchone()
        except Exception as ex:
            cbexc(ex)
            return 'break'
        self._hover_hide()
        if not row:
            return 'break'
        try:
            self.open_detail(row)
            self.root.after(500, self._dbl_play)
        except Exception as ex:
            cbexc(ex)
        return 'break'

    def is_visible_still(self, path):
        try:
            return os.path.exists(path)
        except Exception:
            return False

    def _place_hover(self, win, x, y):
        try:
            win.update_idletasks()
            w = win.winfo_reqwidth()
            h = win.winfo_reqheight()
            sw = win.winfo_screenwidth()
            sh = win.winfo_screenheight()
            px = x + 18
            py = y + 18
            if px + w > sw - 8:
                px = x - w - 18
            if py + h > sh - 40:
                py = y - h - 18
            win.geometry('%dx%d+%d+%d' % (w, h, max(0, px), max(0, py)))
        except Exception as ex:
            cbexc(ex)

    def _hover_hide(self):
        self._hover_cancel()
        win = getattr(self, '_hover_win', None)
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass
        self._hover_win = None
        self._hover_path = None

    # ---------- 拖动排序 ----------
    def _drag_begin(self, ev):
        self._drag_from = _card_for(ev.widget)
        self._drag_origin = (ev.x_root, ev.y_root)
        self._drag_active = False
        self._drag_moved = False
        if self._drag_from is not None:
            self._drag_from.bind('<B1-Motion>', self._drag_move)
            self._drag_from.bind('<ButtonRelease-1>', self._drag_end)
        return None

    def _drag_move(self, ev):
        if self._drag_from is None:
            return None
        if not self._drag_active:
            ox, oy = self._drag_origin
            if abs(ev.x_root - ox) < z(8) and abs(ev.y_root - oy) < z(8):
                return None
            self._drag_active = True
            self._hover_hide()
            try:
                self._drag_from.config(highlightthickness=2, highlightbackground=ACCENT)
            except Exception:
                pass
        self._drag_moved = True
        tgt = _card_for(self.root.winfo_containing(ev.x_root, ev.y_root))
        self._drag_hl(tgt)
        return 'break'

    def _drag_hl(self, tgt):
        old = getattr(self, '_drag_tgt', None)
        if old is tgt:
            return
        if old is not None and old.winfo_exists():
            try:
                old.config(highlightthickness=0)
            except Exception:
                pass
        self._drag_tgt = tgt
        if tgt is not None and tgt is not self._drag_from:
            try:
                tgt.config(highlightthickness=2, highlightbackground='#7ee787')
            except Exception:
                pass

    def _drag_end(self, ev=None):
        src = getattr(self, '_drag_from', None)
        tgt = getattr(self, '_drag_tgt', None)
        moved = getattr(self, '_drag_active', False)
        for w in (src, tgt):
            if w is not None:
                try:
                    w.config(highlightthickness=0)
                except Exception:
                    pass
        self._drag_from = None
        self._drag_tgt = None
        self._drag_active = False
        if moved and src is not None and tgt is not None and src is not tgt:
            self._reorder_items(src, tgt)
        elif not moved and src is not None:
            cb = getattr(src, 'on_click_ref', None)
            if cb is not None:
                cb(ev)
        return 'break'

    def _reorder_items(self, src, tgt):
        a, b = src.card_idx, tgt.card_idx
        if a is None or b is None or a == b:
            return
        try:
            rows = list(self.items or [])
            if not (0 <= a < len(rows) and 0 <= b < len(rows)):
                return
            item = rows.pop(a)
            rows.insert(b, item)
            self.sort_key = 'manual'
            self.con.executemany('UPDATE items SET sort_order=? WHERE id=?',
                                 [(i, r[0]) for i, r in enumerate(rows)])
            self.con.commit()
            self.items = rows
            if hasattr(self, 'sort_btn'):
                self.sort_btn.config(text='排序：手动顺序')
            self.load_items()
        except Exception as ex:
            cbexc(ex)
            msgbox.showerror('排序失败', '调整顺序时出错：\n%s' % ex)

    def set_rating_filter(self, key, refresh=True):
        self.rating_filter = key
        for k, c in self.rating_chips.items():
            on = (k == key)
            c.config(bg=ACCENT if on else BTN, fg='white' if on else BTN_FG)
        if refresh:
            self.load_items()

    def set_kind(self, key, refresh=True):
        self.kind_filter = key
        for k, c in getattr(self, 'kind_chips', {}).items():
            on = (k == key)
            c.config(bg=ACCENT if on else BTN, fg='white' if on else BTN_FG)
        if refresh and self.page == 'items':
            self.load_items()

    def set_res(self, label, refresh=True):
        self.res_filter = label
        for k, c in self.res_chips.items():
            on = (k == label)
            c.config(bg=ACCENT if on else BTN, fg='white' if on else BTN_FG)
        if refresh:
            self.load_items()

    def _paint_meta_filters(self):
        """机型 / 色彩两行 chip：值从库里现取，没数据就把整行藏起来。"""
        try:
            cams = [r[0] for r in self.con.execute(
                "SELECT camera FROM items WHERE COALESCE(camera,'')<>'' "
                "GROUP BY camera ORDER BY COUNT(*) DESC LIMIT 10")]
            seen = {}
            for r in self.con.execute("SELECT tags FROM items WHERE COALESCE(tags,'')<>''"):
                for t in str(r[0]).replace('，', ',').split(','):
                    t = t.strip()
                    if t in COLOR_TAGS:
                        seen[t] = seen.get(t, 0) + 1
            cs = [k for k, _ in sorted(seen.items(), key=lambda kv: -kv[1])][:10]
        except Exception as ex:
            cbexc(ex); cams, cs = [], []
        for bar, chips, title, values, cur, setter in (
                (self.cam_bar, self.cam_chips, '机型', cams, self.cam_filter, self.set_cam),
                (self.cs_bar, self.cs_chips, '色彩', cs, self.cs_filter, self.set_cs)):
            for w in bar.winfo_children():
                w.destroy()
            chips.clear()
            if not values:
                bar.config(height=0)
                continue
            bar.config(height=z(38))
            SW.Label(bar, text=title, bg=BG, fg=DIM,
                     font=('Microsoft YaHei', 9)).pack(side='left', padx=(16, 6))
            for key, label in [('', '全部')] + [(v, v) for v in values]:
                c = SW.Label(bar, text=label, bg=ACCENT if key == cur else BTN,
                             fg='white' if key == cur else BTN_FG,
                             font=('Microsoft YaHei', 9), padx=10, pady=2, cursor='hand2')
                c.pack(side='left', padx=4, pady=7)
                c.bind('<Button-1>', lambda e, k=key, s=setter: s(k))
                chips[key] = c

    def set_cam(self, key, refresh=True):
        self.cam_filter = key
        for k, c in self.cam_chips.items():
            on = (k == key)
            c.config(bg=ACCENT if on else BTN, fg='white' if on else BTN_FG)
        if refresh:
            self.load_items()

    def set_cs(self, key, refresh=True):
        self.cs_filter = key
        for k, c in self.cs_chips.items():
            on = (k == key)
            c.config(bg=ACCENT if on else BTN, fg='white' if on else BTN_FG)
        if refresh:
            self.load_items()


    def popup(self, dlg):
        try:
            dlg.transient(getattr(dlg, 'master', None) or self.root)
            dlg.grab_set()
            dlg.lift()
            dlg.attributes('-topmost', True)
            dlg.after(200, lambda: dlg.attributes('-topmost', False))
            dlg.focus_force()
        except Exception as e:
            log('popup err %s' % e)


    def build_tag_picker(self, parent, initial=''):
        """预制标签点选器，返回 (读取函数, 容器)。"""
        cur = [t.strip() for t in (initial or '').replace('，', ',').split(',') if t.strip()]
        state = {}

        box = SW.Frame(parent, bg=BG)
        for gname, opts in self.tag_groups:
            row = SW.Frame(box, bg=BG)
            row.pack(fill='x', pady=2)
            SW.Label(row, text=gname, bg=BG, fg=DIM, font=('Microsoft YaHei', 9), width=5, anchor='w').pack(side='left')
            for o in opts:
                state[o] = tk.BooleanVar(value=(o in cur))
                def make_cmd(opt=o):
                    return lambda: None
                c = SW.Checkbutton(row, text=o, variable=state[o], bg=BG, fg=BTN_FG,
                                   selectcolor='#1f6feb', activebackground=BG, activeforeground='white',
                                   font=('Microsoft YaHei', 8), bd=0, highlightthickness=0)
                c.pack(side='left', padx=1)

        crow = SW.Frame(box, bg=BG)
        crow.pack(fill='x', pady=(6, 2))
        SW.Label(crow, text='自定义', bg=BG, fg=DIM, font=('Microsoft YaHei', 9), width=5,
                 anchor='w').pack(side='left')
        custom = SW.Entry(crow, bg=HEAD, fg=FG, insertbackground=FG, relief='flat', highlightthickness=1, highlightbackground=LINE,
                          font=('Microsoft YaHei', 9))
        custom.pack(side='left', fill='x', expand=True, ipady=3)
        preset_set = {o for _, opts in self.tag_groups for o in opts}
        custom_val = [t for t in cur if t not in preset_set]
        custom.insert(0, ','.join(custom_val))

        def read():
            picked = [o for o, v in state.items() if v.get()]
            extra = [t.strip() for t in custom.get().replace('，', ',').split(',') if t.strip()]
            out = []
            for t in picked + extra:
                if t not in out:
                    out.append(t)
            return ','.join(out)

        box._state = state          # 供键盘快捷（P/X）回填勾选
        box._custom = custom
        return read, box


    def preview_tag_dialog(self, path, proj, grp, idx, total, last_tags='', parent=None):
        """导入/上传前逐条预览并打标签。返回 dict 或 None(取消整批)。"""
        res = {'ok': False, 'apply_all': False, 'no_more': False, 'skip_tags': False,
               'proj': proj, 'grp': grp, 'tags': last_tags, 'note': '', 'skip': False}
        dlg = SW.Toplevel(parent or self.root)
        dlg.title('预览与标签')
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = min(z(1180), sw - z(120)), min(z(760), sh - z(120))
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw - W) // 2, (sh - H) // 2 - 20))
        dlg.configure(bg=PANEL)
        self.popup(dlg)

        head = SW.Frame(dlg, bg=HEAD, height=54)
        head.pack(fill='x'); head.pack_propagate(False)
        SW.Label(head, text='导入预览 · 添加标签', bg=HEAD, fg=FG,
                 font=('Microsoft YaHei', 13, 'bold')).pack(side='left', padx=22, pady=13)
        SW.Label(head, text=f'第 {idx} / {total} 个文件', bg=HEAD, fg=DIM,
                 font=('Microsoft YaHei', 10)).pack(side='right', padx=22)

        body = SW.Frame(dlg, bg=PANEL)
        body.pack(fill='both', expand=True, padx=18, pady=12)

        left = SW.Frame(body, bg=PANEL)
        left.pack(side='left', fill='both', expand=True)
        pvwrap = SW.Frame(left, bg='#05070a', height=470)
        pvwrap.pack(fill='x')
        pvwrap.pack_propagate(False)
        self._pv = SW.Label(pvwrap, bg='#05070a', text='载入预览…', fg=DIM, font=('Microsoft YaHei', 10))
        self._pv.place(relx=0.5, rely=0.5, anchor='center')
        self._strip = SW.Label(left, bg=PANEL, text='', fg=DIM)
        self._strip.pack(pady=(10, 0))

        right = SW.Frame(body, bg=PANEL, width=430)
        right.pack(side='left', fill='y', padx=(18, 0))
        right.pack_propagate(False)
        SW.Label(right, text=os.path.basename(path), bg=PANEL, fg=FG, font=('Microsoft YaHei', 10, 'bold'),
                 wraplength=410, justify='left', anchor='w').pack(fill='x', pady=(0, 10))

        row = SW.Frame(right, bg=PANEL)
        row.pack(fill='x', pady=2)
        SW.Label(row, text='项目', bg=PANEL, fg=DIM, font=('Microsoft YaHei', 9), width=4, anchor='w').pack(side='left')
        e_proj = SW.Entry(row, bg=HEAD, fg=FG, insertbackground=FG, relief='flat',
                          highlightthickness=1, highlightbackground=LINE, font=('Microsoft YaHei', 10))
        e_proj.pack(side='left', fill='x', expand=True, ipady=3)
        e_proj.insert(0, proj or '')
        row = SW.Frame(right, bg=PANEL)
        row.pack(fill='x', pady=2)
        SW.Label(row, text='分组', bg=PANEL, fg=DIM, font=('Microsoft YaHei', 9), width=4, anchor='w').pack(side='left')
        e_grp = SW.Entry(row, bg=HEAD, fg=FG, insertbackground=FG, relief='flat',
                         highlightthickness=1, highlightbackground=LINE, font=('Microsoft YaHei', 10))
        e_grp.pack(side='left', fill='x', expand=True, ipady=3)
        e_grp.insert(0, grp or '')

        SW.Label(right, text='标签', bg=PANEL, fg=DIM, font=('Microsoft YaHei', 9), anchor='w').pack(fill='x', pady=(10, 2))
        _last = last_tags or self.get_setting('import_last_tags', '')
        read_tags, tagbox = self.build_tag_picker(right, _last)
        tagbox.pack(fill='x')

        # ---- 星级：打标时顺手打分 ----
        try:
            _r0 = self.con.execute('SELECT COALESCE(rating,0) FROM items WHERE path=?',
                                   (os.path.abspath(path),)).fetchone()
            _rating0 = int(_r0[0]) if _r0 else 0
        except Exception:
            _rating0 = 0
        rate_state = {'v': _rating0}

        srow = SW.Frame(right, bg=PANEL)
        srow.pack(fill='x', pady=(8, 0))
        SW.Label(srow, text='评分', bg=PANEL, fg=DIM, font=('Microsoft YaHei', 9),
                 width=4, anchor='w').pack(side='left')
        stars = []
        for _n in range(1, 6):
            _l = SW.Label(srow, text='★', bg=PANEL, fg=LINE, font=('Microsoft YaHei', 15),
                          cursor='hand2')
            _l.pack(side='left', padx=z(2))
            stars.append(_l)

        def paint_stars():
            for _i, _l in enumerate(stars, 1):
                _l.config(fg='#f2cc60' if _i <= rate_state['v'] else '#3d444d')

        def set_rating(v):
            rate_state['v'] = 0 if rate_state['v'] == v else v
            paint_stars()

        for _n, _l in enumerate(stars, 1):
            _l.bind('<Button-1>', lambda e, v=_n: set_rating(v))
        paint_stars()

        row = SW.Frame(right, bg=PANEL)
        row.pack(fill='x', pady=(8, 0))
        SW.Label(row, text='备注', bg=PANEL, fg=DIM, font=('Microsoft YaHei', 9), width=4, anchor='w').pack(side='left')
        e_note = SW.Entry(row, bg=HEAD, fg=FG, insertbackground=FG, relief='flat',
                          highlightthickness=1, highlightbackground=LINE, font=('Microsoft YaHei', 10))
        e_note.pack(side='left', fill='x', expand=True, ipady=3)

        foot = SW.Frame(dlg, bg=HEAD, height=62)
        foot.pack(fill='x', side='bottom')
        foot.pack_propagate(False)
        no_more = tk.BooleanVar(value=False)
        SW.Checkbutton(foot, text='以后不再弹出（全部沿用当前标签）', variable=no_more, bg=HEAD, fg=DIM,
                       selectcolor=BTN, activebackground='#161b22', font=('Microsoft YaHei', 9),
                       bd=0, highlightthickness=0).pack(side='left', padx=18)

        def grab():
            res['proj'] = e_proj.get().strip()
            res['grp'] = e_grp.get().strip()
            res['tags'] = read_tags().strip()
            res['note'] = e_note.get().strip()
            res['rating'] = rate_state['v']

        def do_save(apply_all=False):
            play_stop()
            grab()
            # 评分不在这里写库：此刻记录还没进来（无 id 无行），交给 upsert 的 INSERT
            # 用户主动清空标签时也要记住「空」，否则下次又把旧标签带回来
            self.set_setting('import_last_tags', res.get('tags') or '')
            res['ok'] = True
            res['apply_all'] = apply_all
            res['no_more'] = bool(no_more.get())
            dlg.grab_release()
            dlg.destroy()

        def do_skip():
            play_stop()
            res['skip'] = True
            dlg.grab_release()
            dlg.destroy()

        def do_skip_tags():
            play_stop()
            """本次剩下的一律不打标，直接入库。"""
            res['skip_tags'] = True
            res['ok'] = True
            dlg.grab_release()
            dlg.destroy()

        SW.Button(foot, text='保存并继续', command=lambda: do_save(False), bg=ACCENT, fg='white', relief='flat',
                  font=('Microsoft YaHei', 10), padx=18, pady=6, bd=0, cursor='hand2').pack(side='right', padx=(6, 18), pady=12)
        SW.Button(foot, text='全部应用', command=lambda: do_save(True), bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 10), padx=16, pady=6, bd=0, cursor='hand2').pack(side='right', padx=6, pady=12)
        SW.Button(foot, text='不导入这个', command=do_skip, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 10), padx=16, pady=6, bd=0, cursor='hand2').pack(side='right', padx=6, pady=12)
        SW.Button(foot, text='跳过本次打标', command=do_skip_tags, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 10), padx=16, pady=6, bd=0,
                  cursor='hand2').pack(side='right', padx=6, pady=12)

        dlg.protocol('WM_DELETE_WINDOW', lambda: (play_stop(), do_save(True)))
        dlg.bind('<Destroy>', lambda e: play_stop() if e.widget is dlg else None)
        dlg.bind('<Escape>', lambda e: do_skip())
        dlg.bind('<Return>', lambda e: do_save(False))

        # 键盘：1–5 打分 / 0 清除 / 空格播放暂停 / P 精选 / X 废片
        def key_ok():
            w = dlg.focus_get()
            return not (w is not None and w.winfo_class() in ('Entry', 'TEntry'))

        def quick_tag(tag):
            try:
                cur = read_tags().strip()
                merged = self.merge_tags(cur, tag)
                want = [t.strip() for t in merged.replace('，', ',').split(',') if t.strip()]
                st = getattr(tagbox, '_state', {})
                for o, v in st.items():
                    v.set(o in want)
                ce = getattr(tagbox, '_custom', None)
                if ce is not None:
                    preset = set(st.keys())
                    ce.delete(0, 'end')
                    ce.insert(0, ','.join([t for t in want if t not in preset]))
            except Exception as e:
                log('quick tag err %s' % e)

        def bind_key(seq, fn):
            def handler(e):
                if not key_ok():
                    return None
                fn()
                return 'break'
            dlg.bind(seq, handler)

        for _n in range(1, 6):
            bind_key(str(_n), lambda v=_n: set_rating(v))
        bind_key('0', lambda: set_rating(0))
        bind_key('<space>', play_toggle)
        bind_key('p', lambda: quick_tag('精选'))
        bind_key('P', lambda: quick_tag('精选'))
        bind_key('x', lambda: quick_tag('废片'))
        bind_key('X', lambda: quick_tag('废片'))

        # ---- 播放预览：和详情页同一套流式解码，画面贴在这张预览图上 ----
        try:
            _row = self.con.execute('SELECT dur, res FROM items WHERE path=?',
                                    (os.path.abspath(path),)).fetchone()
        except Exception:
            _row = None
        _dur = (_row[0] if _row else 0) or 0
        _res = (_row[1] if _row else '') or ''
        play_fps = self._play_fps_for(_res)
        ps = {'on': False, 'proc': None, 'gen': 0, 'q': None, 'after': None}

        def play_stop():
            ps['gen'] += 1
            ps['on'] = False
            if ps['after']:
                try:
                    dlg.after_cancel(ps['after'])
                except Exception:
                    pass
                ps['after'] = None
            p = ps['proc']
            ps['proc'] = None
            if p is not None:
                try:
                    p.kill()
                    p.wait(timeout=1)
                except Exception:
                    pass
                try:
                    CHILDREN.discard(p)
                except Exception:
                    pass
            stop_audio()
            try:
                btn_play.config(text='▶ 播放')
                self._pv.config(text='')
            except Exception:
                pass

        def play_pump(gen):
            if not ps['on'] or gen != ps['gen']:
                return
            frame = None
            try:
                while True:
                    frame = ps['q'].get_nowait()
            except queue.Empty:
                pass
            if frame is not None:
                try:
                    from io import BytesIO
                    im = Image.open(BytesIO(frame)).convert('RGB')
                    im.thumbnail((z(760), z(460)))
                    self._pv_img = ImageTk.PhotoImage(im)
                    if self._pv.winfo_exists():
                        self._pv.config(image=self._pv_img, text='')
                except Exception as e:
                    log('tag dlg play frame err %s' % e)
            ps['after'] = dlg.after(20, lambda: play_pump(gen))

        def play_start():
            play_stop()
            if not path or not os.path.exists(path) or not FF:
                return
            ps['gen'] += 1
            gen = ps['gen']
            ps['q'] = queue.Queue(maxsize=4)
            args = [FF, '-nostdin', '-hide_banner', '-loglevel', 'error',
                    '-hwaccel', 'd3d11va', '-ss', '0', '-i', path,
                    '-an', '-vf', 'fps=%d,scale=%d:-2' % (play_fps, z(900)),
                    '-q:v', '5', '-f', 'image2pipe', '-vcodec', 'mjpeg', '-']
            try:
                proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL,
                                        creationflags=CREATE_NO_WINDOW if os.name == 'nt' else 0,
                                        bufsize=1 << 20)
            except Exception as e:
                log('tag dlg play spawn err %s' % e)
                return
            ps['proc'] = proc
            CHILDREN.add(proc)
            ps['on'] = True
            try:
                btn_play.config(text='⏸ 暂停')
                self._pv.config(text='')
            except Exception:
                pass

            def reader():
                buf = b''
                try:
                    while True:
                        chunk = proc.stdout.read(65536)
                        if not chunk:
                            break
                        buf += chunk
                        while True:
                            a = buf.find(b'\xff\xd8')
                            if a < 0:
                                buf = buf[-2:]
                                break
                            b2 = buf.find(b'\xff\xd9', a + 2)
                            if b2 < 0:
                                break
                            fr = buf[a:b2 + 2]
                            buf = buf[b2 + 2:]
                            try:
                                ps['q'].put_nowait(fr)
                            except queue.Full:
                                try:
                                    ps['q'].get_nowait()
                                    ps['q'].put_nowait(fr)
                                except Exception:
                                    pass
                except Exception as e:
                    log('tag dlg play reader err %s' % e)
                finally:
                    try:
                        proc.stdout.close()
                    except Exception:
                        pass
            threading.Thread(target=reader, daemon=True).start()
            play_pump(gen)
            start_audio()

        def play_toggle():
            if ps['on']:
                play_stop()
            else:
                play_start()

        btn_play = SW.Button(pvwrap, text='▶ 播放', command=play_toggle, bg='#238636', fg='white',
                             relief='flat', font=('Microsoft YaHei', 9), padx=z(10), pady=z(2),
                             bd=0, cursor='hand2')
        btn_play.place(x=z(10), y=z(10))

        # 声音开关：默认开（打标时听一下现场声很有用）；长片只放前 5 分钟
        aud = {'on': tk.BooleanVar(value=True), 'clip': None}

        def start_audio():
            if not aud['on'].get():
                return

            def work():
                return audio_wav(path, 0, min(_dur or 60, 300))

            def done(w):
                try:
                    if not w:
                        return
                    if not dlg.winfo_exists():
                        return
                    if aud['clip'] is None:
                        aud['clip'] = AudioClip()
                    if aud['clip'].open(w):
                        aud['clip'].play(0)
                except Exception as e:
                    log('tag dlg audio err %s' % e)
            self.async_do(work, done)

        def stop_audio():
            try:
                if aud['clip'] is not None:
                    aud['clip'].close()      # 只 stop 会让 WAV 一直被占着
                    aud['clip'] = None
            except Exception:
                pass

        SW.Checkbutton(pvwrap, text='声音', variable=aud['on'], bg='#05070a', fg=BTN_FG,
                       selectcolor=BTN, activebackground='#05070a',
                       activeforeground='white', bd=0, highlightthickness=0,
                       font=('Microsoft YaHei', 9)).place(x=z(96), y=z(10))

        # 注意：子线程只做 ffmpeg/PIL 的重活，所有 Tk 操作必须回到主线程（done 回调）
        def preview_done(t):
            try:
                if not self._pv.winfo_exists():
                    return
                if not t:
                    self._pv.config(text='无法预览')
                    return
                im = Image.open(t).convert('RGB')
                im.thumbnail((z(760), z(460)))
                self._pv_img = ImageTk.PhotoImage(im)
                self._pv.config(image=self._pv_img, text='')
            except Exception as e:
                log('preview err %s' % e)

        def strip_done(s2):
            try:
                if not s2 or not self._strip.winfo_exists():
                    return
                im = Image.open(s2).convert('RGB')
                im.thumbnail((z(760), z(120)))
                self._strip_img = ImageTk.PhotoImage(im)
                self._strip.config(image=self._strip_img, text='')
            except Exception as e:
                log('strip err %s' % e)

        def build_strip():
            try:
                dur_total = probe(path)[0] or 30
            except Exception:
                dur_total = 30
            return filmstrip(path, dur_total if 5 <= dur_total <= 1800 else 30, n=4, wid=z(210))

        self.async_do(lambda: thumb(path, wid=z(700)), preview_done)
        self.async_do(build_strip, strip_done)


        self.root.wait_window(dlg)
        return None if (not res['ok'] and not res['skip']) else res


    # ---------- 拷卡（SD → 素材库） ----------
    def open_card_copy(self):
        src = filedialog.askdirectory(title='选择 SD 卡目录（DCIM 或素材根目录）')
        if not src:
            return
        dest_root = media_root()
        try:
            os.makedirs(dest_root, exist_ok=True)
        except Exception as e:
            messagebox.showerror('拷卡', f'目标目录不可写：{e}')
            return

        dlg = SW.Toplevel(self.root)
        dlg.title('拷卡 · SD → 素材库')
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = min(z(860), sw - z(160)), min(z(460), sh - z(160))
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw - W) // 2, (sh - H) // 2))
        dlg.configure(bg=BG)
        self.popup(dlg)

        SW.Label(dlg, text='拷卡（SD 卡 → 素材库）', bg=BG, fg=FG,
                 font=('Microsoft YaHei', 13, 'bold')).pack(anchor='w', padx=20, pady=(16, 8))

        info = SW.Frame(dlg, bg=BG)
        info.pack(fill='x', padx=20)
        SW.Label(info, text='来源', bg=BG, fg=DIM, font=('Microsoft YaHei', 9), width=6,
                 anchor='w').pack(side='left')
        SW.Label(info, text=src, bg=BG, fg=BTN_FG, font=('Microsoft YaHei', 9),
                 anchor='w').pack(side='left', fill='x', expand=True)

        info2 = SW.Frame(dlg, bg=BG)
        info2.pack(fill='x', padx=20, pady=4)
        SW.Label(info2, text='目标', bg=BG, fg=DIM, font=('Microsoft YaHei', 9), width=6,
                 anchor='w').pack(side='left')
        SW.Label(info2, text=dest_root, bg=BG, fg=BTN_FG, font=('Microsoft YaHei', 9),
                 anchor='w').pack(side='left', fill='x', expand=True)

        row = SW.Frame(dlg, bg=BG)
        row.pack(fill='x', padx=20, pady=(8, 0))
        SW.Label(row, text='项目名', bg=BG, fg=DIM, font=('Microsoft YaHei', 9), width=6,
                 anchor='w').pack(side='left')
        e_proj = SW.Entry(row, bg=HEAD, fg=FG, insertbackground=FG, relief='flat',
                          highlightthickness=1, highlightbackground=LINE, font=('Microsoft YaHei', 10))
        e_proj.pack(side='left', fill='x', expand=True, ipady=4)
        e_proj.insert(0, time.strftime('%Y%m%d') + '_新素材')

        btn_pick_proj = SW.Button(row, text='选择已有…', bg=BTN, fg=BTN_FG, relief='flat',
                                  font=('Microsoft YaHei', 9), padx=10, pady=2, bd=0, cursor='hand2')

        def choose_project():
            rows = [r[0] for r in self.con.execute(
                "SELECT DISTINCT COALESCE(project,'未分类') FROM items ORDER BY 1")]
            if not rows:
                messagebox.showinfo('选择项目', '库里还没有项目，直接输入新名字就行。')
                return
            menu = tk.Menu(dlg, tearoff=0, bg=HEAD, fg=FG, activebackground=ACCENT,
                           activeforeground='white', bd=0)
            for pj in rows:
                menu.add_command(label=pj, command=lambda v=pj: (e_proj.delete(0, 'end'),
                                                                 e_proj.insert(0, v)))
            try:
                menu.tk_popup(btn_pick_proj.winfo_rootx(),
                              btn_pick_proj.winfo_rooty() + btn_pick_proj.winfo_height())
            finally:
                menu.grab_release()

        btn_pick_proj.config(command=choose_project)
        btn_pick_proj.pack(side='left', padx=(8, 0))

        trow = SW.Frame(dlg, bg=BG)
        trow.pack(fill='x', padx=20, pady=(8, 0))
        SW.Label(trow, text='本批标签', bg=BG, fg=DIM, font=('Microsoft YaHei', 9), width=6,
                 anchor='w').pack(side='left', padx=(0, 10))
        batch = {'tags': ''}
        _dlg_on = self.import_dialog_enabled()
        lbl_tags = SW.Label(trow, text=('未选择（导入时逐条预览打标）' if _dlg_on else
                                        '未选择（逐条打标的开关当前是「关」，导入不会弹窗）'),
                            bg=BG, fg=('#8b949e' if _dlg_on else '#f0b429'),
                            font=('Microsoft YaHei', 9), anchor='w')
        lbl_tags.pack(side='left', fill='x', expand=True, padx=(0, 8))

        def pick_batch_tags():
            tdlg = SW.Toplevel(dlg)
            tdlg.title('本批标签')
            sw2, sh2 = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            W2, H2 = min(z(660), sw2 - z(120)), min(z(470), sh2 - z(120))
            tdlg.geometry('%dx%d+%d+%d' % (W2, H2, (sw2 - W2) // 2, (sh2 - H2) // 2))
            tdlg.configure(bg=BG)
            self.popup(tdlg)
            SW.Label(tdlg, text='给本批素材统一打标签', bg=BG, fg=FG,
                     font=('Microsoft YaHei', 12, 'bold')).pack(anchor='w', padx=z(16), pady=(z(12), z(2)))
            SW.Label(tdlg, text='这些标签会加到本批全部文件上；单个文件仍需单独标签的话，请留空。',
                     bg=BG, fg=DIM, font=('Microsoft YaHei', 8), wraplength=z(600),
                     justify='left').pack(anchor='w', padx=z(16), pady=(0, z(6)))
            read, picker = self.build_tag_picker(tdlg, batch['tags'])
            picker.pack(fill='x', padx=z(16))
            bar2 = SW.Frame(tdlg, bg=BG)
            bar2.pack(side='bottom', fill='x', padx=z(16), pady=z(9))

            def ok():
                batch['tags'] = read().strip()
                lbl_tags.config(text=batch['tags'] or '未选择（导入时逐条打标）',
                                fg=TAG_FG if batch['tags'] else '#8b949e')
                try:
                    refresh_mode()
                except Exception:
                    pass
                tdlg.grab_release()
                tdlg.destroy()

            def clear():
                batch['tags'] = ''
                lbl_tags.config(text='未选择（导入时逐条打标）', fg=DIM)
                try:
                    refresh_mode()
                except Exception:
                    pass
                tdlg.grab_release()
                tdlg.destroy()
            SW.Button(bar2, text='确定', command=ok, bg='#238636', fg='white', relief='flat',
                      font=('Microsoft YaHei', 9), padx=z(18), pady=z(5), bd=0,
                      cursor='hand2').pack(side='right')
            SW.Button(bar2, text='清空', command=clear, bg=BTN, fg=BTN_FG, relief='flat',
                      font=('Microsoft YaHei', 9), padx=z(14), pady=z(5), bd=0,
                      cursor='hand2').pack(side='right', padx=z(8))
            SW.Button(bar2, text='取消', command=lambda: (tdlg.grab_release(), tdlg.destroy()),
                      bg=BTN, fg=BTN_FG, relief='flat', font=('Microsoft YaHei', 9),
                      padx=z(14), pady=z(5), bd=0, cursor='hand2').pack(side='right')

        SW.Button(trow, text='选择标签…', command=pick_batch_tags, bg=BTN, fg=BTN_FG,
                  relief='flat', font=('Microsoft YaHei', 9), padx=10, pady=2, bd=0,
                  cursor='hand2').pack(side='right')

        opts = SW.Frame(dlg, bg=BG)
        opts.pack(fill='x', padx=20, pady=(8, 0))
        v_verify = tk.BooleanVar(value=True)
        v_import = tk.BooleanVar(value=True)
        v_backup = tk.BooleanVar(value=True)
        SW.Checkbutton(opts, text='复制后校验大小', variable=v_verify, bg=BG, fg=BTN_FG,
                       selectcolor=BTN, activebackground=BG, font=('Microsoft YaHei', 9),
                       bd=0, highlightthickness=0).pack(side='left')
        SW.Checkbutton(opts, text='复制完导入素材库', variable=v_import, bg=BG, fg=BTN_FG,
                       selectcolor=BTN, activebackground=BG, font=('Microsoft YaHei', 9),
                       bd=0, highlightthickness=0).pack(side='left', padx=14)
        v_tag_mode = tk.StringVar(value=self.import_mode())
        _mbar = SW.Frame(dlg, bg=BG)
        _mbar.pack(fill='x', padx=20, pady=(4, 0))
        SW.Label(_mbar, text='打标方式', bg=BG, fg=DIM,
                 font=('Microsoft YaHei', 9)).pack(side='left', padx=(0, 8))
        for _k, _label in (('each', '逐条打标'), ('batch', '整批标签'), ('none', '不打标')):
            SW.Radiobutton(_mbar, text=_label, variable=v_tag_mode, value=_k, bg=BG, fg=BTN_FG,
                           selectcolor=BTN, activebackground=BG, font=('Microsoft YaHei', 9),
                           bd=0, highlightthickness=0).pack(side='left', padx=(0, 10))

        # 动手前就把「会发生什么」说清楚
        mode_lbl = SW.Label(dlg, text='', bg=BG, fg=ACCENT, font=('Microsoft YaHei', 9), anchor='w')
        mode_lbl.pack(fill='x', padx=20, pady=(6, 0))

        def refresh_mode(*_):
            m = v_tag_mode.get()
            if not v_import.get():
                txt, col = '导入方式：不会入库（只复制文件）', DIM
            elif m == 'none':
                txt, col = '导入方式：直接入库，这批不打标（最快）', '#f0b429'
            elif m == 'batch':
                if batch['tags'].strip():
                    txt, col = ('导入方式：整批套「%s」，不逐条弹窗' % batch['tags'].strip()), TAG_FG
                else:
                    txt, col = '导入方式：整批标签（下次点「开始」时会让你选一次标签）', ACCENT
            elif batch['tags'].strip():
                txt, col = ('导入方式：逐条预览打标（「%s」作为默认标签，每条都能改）'
                            % batch['tags'].strip()), TAG_FG
            else:
                txt, col = '导入方式：逐条预览打标（每个视频弹一次，图片直接入库）', TAG_FG
            try:
                mode_lbl.config(text=txt, fg=col)
            except Exception:
                pass

        v_import.trace_add('write', refresh_mode)

        def sync_mode(*_):
            refresh_mode()
            try:
                m2 = v_tag_mode.get()
                self.set_setting('import_mode', m2)
                self.set_setting('import_dialog', '1' if m2 == 'each' else '0')
                self.import_btn.config(text=self._import_btn_text())
            except Exception as e:
                log('sync import mode err %s' % e)

        v_tag_mode.trace_add('write', sync_mode)

        brow = SW.Frame(dlg, bg=BG)
        brow.pack(fill='x', padx=20, pady=(6, 0))
        SW.Checkbutton(brow, text='同时备份一份到电脑', variable=v_backup, bg=BG, fg=BTN_FG,
                       selectcolor=BTN, activebackground=BG, font=('Microsoft YaHei', 9),
                       bd=0, highlightthickness=0).pack(side='left')
        e_backup = SW.Entry(brow, bg=HEAD, fg=FG, insertbackground=FG, relief='flat',
                            highlightthickness=1, highlightbackground=LINE, font=('Microsoft YaHei', 9))
        e_backup.pack(side='left', fill='x', expand=True, padx=(10, 6), ipady=3)
        e_backup.insert(0, r'D:\备份\拷卡备份')

        def pick_backup():
            d0 = filedialog.askdirectory(title='选择备份目录')
            if d0:
                e_backup.delete(0, 'end')
                e_backup.insert(0, d0)
        SW.Button(brow, text='浏览', command=pick_backup, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=10, pady=2, bd=0, cursor='hand2').pack(side='left')

        prog = SW.Frame(dlg, bg=BG)
        prog.pack(fill='x', padx=20, pady=(12, 0))
        bar = SW.Canvas(prog, height=10, bg=BTN, highlightthickness=0)
        bar.pack(fill='x')
        fill = bar.create_rectangle(0, 0, 0, 10, fill=ACCENT, width=0)
        lbl = SW.Label(dlg, text='等待开始', bg=BG, fg=DIM, font=('Microsoft YaHei', 9), anchor='w')
        lbl.pack(fill='x', padx=20, pady=(6, 0))
        txt = SW.Text(dlg, height=6, bg=BG, fg=BTN_FG, relief='flat',
                      font=('Microsoft YaHei', 9), insertbackground=FG)
        txt.pack(fill='both', expand=True, padx=20, pady=(8, 0))

        btns = SW.Frame(dlg, bg=BG)
        btns.pack(fill='x', padx=20, pady=10)
        state = {'running': False, 'cancel': False}

        def logline(m):
            txt.insert('end', m + '\n')
            txt.see('end')

        refresh_mode()

        def start():
            if state['running']:
                return
            proj = e_proj.get().strip() or '新素材'
            if any(c in proj for c in '\\/:*?"<>|'):
                messagebox.showerror('拷卡', '项目名不能包含 \\ / : * ? " < > |')
                return
            state['running'] = True
            state['cancel'] = False
            btn_start.config(state='disabled')
            # Tk 变量只能在主线程读：这里先取好，worker 里只用普通值
            do_backup = bool(v_backup.get())
            do_verify = bool(v_verify.get())
            do_import = bool(v_import.get())
            backup_dir = e_backup.get().strip()

            def work():
                dst_dir = os.path.join(dest_root, proj)
                targets = [('U盘', dst_dir)]
                if do_backup:
                    bdir = backup_dir or r'D:\备份\拷卡备份'
                    targets.append(('备份', os.path.join(bdir, proj)))
                files = []
                for base, _, fs in os.walk(src):
                    for fn in fs:
                        if is_junk_name(fn) or fn.lower().endswith('.ds_store'):
                            continue
                        if fn.lower().endswith(('.mp4', '.mov', '.m4v', '.mkv', '.avi',
                                                 '.jpg', '.jpeg', '.png', '.lrf', '.srt', '.wav', '.thm')):
                            files.append(os.path.join(base, fn))
                total = len(files)
                tnames = ' + '.join(t[0] for t in targets)
                self._q.put((lambda r: lbl.config(text=f'共 {total} 个文件，写入 {tnames}…'), None))
                self._q.put((lambda r: logline(f'共 {total} 个文件'), None))
                for label_name, tdir in targets:
                    self._q.put((lambda _r, n=label_name, d=tdir: logline(f'{n} → {d}'), None))

                ok = fail = 0
                total_bytes = 0
                copied = []          # 只在本次拷贝成功的才导入，避免重复导入旧文件
                bk_ok = bk_fail = 0
                # 备份目录先试写一次：不可写就当场说明，别等每个文件都失败
                if do_backup:
                    try:
                        os.makedirs(targets[1][1], exist_ok=True)
                        probe_f = os.path.join(targets[1][1], '.write_test')
                        with open(probe_f, 'wb') as fh:
                            fh.write(b'ok')
                        os.remove(probe_f)
                    except Exception as e:
                        msg = ('!! 备份目录不可写：%s\n   （%s）\n'
                               '   这次只会拷到「U盘」目标，不会做备份。' % (targets[1][1], e))
                        self._q.put((lambda _r, m=msg: logline(m), None))
                        targets = targets[:1]
                        tnames = targets[0][0]
                for i, f in enumerate(files, 1):
                    if state['cancel']:
                        self._q.put((lambda r: logline('已取消'), None))
                        break
                    rel = os.path.relpath(f, src)
                    for label_name, tdir in targets:
                        dst = os.path.join(tdir, rel)
                        try:
                            os.makedirs(os.path.dirname(dst), exist_ok=True)
                            shutil.copy2(f, dst)
                            if do_verify and os.path.getsize(f) != os.path.getsize(dst):
                                raise IOError('大小不一致')
                            if label_name == 'U盘':
                                ok += 1
                                total_bytes += os.path.getsize(dst)
                                copied.append(dst)
                            else:
                                bk_ok += 1
                        except Exception as e:
                            if label_name == 'U盘':
                                fail += 1
                            else:
                                bk_fail += 1
                            msg = f'失败[{label_name}] {os.path.basename(f)}: {e}'
                            self._q.put((lambda _r, m=msg: logline(m), None))
                    frac = i / max(1, total)
                    self._q.put((lambda _r, fr=frac, i=i, n=os.path.basename(f), tn=tnames: (
                        bar.coords(fill, 0, 0, int(bar.winfo_width() * min(1.0, fr)), 10),
                        lbl.config(text=f'{i}/{total}  {n}  →  {tn}'))[-1], None))
                if len(targets) > 1:
                    summary = (f'完成：U 盘成功 {ok}，失败 {fail}；备份成功 {bk_ok}，'
                               f'备份失败 {bk_fail} → {targets[1][1]}（{round(total_bytes / 1073741824, 2)} GB）')
                    if bk_fail:
                        summary += '\n!! 有备份失败，先别格式化 SD 卡'
                else:
                    summary = f'完成：成功 {ok}，失败 {fail}，共 {round(total_bytes / 1073741824, 2)} GB'
                self._q.put((lambda r: logline(summary), None))

                if do_import and ok:
                    # 只导入本次拷贝的文件；以前就在项目里的素材不再重复打标
                    vids = [p_ for p_ in copied if p_.lower().endswith(MEDIA_EXT)]
                    def run_import(_vids=vids, _proj=proj, _lbl=lbl):
                        # 关键：导入前的打标弹窗是独立窗口，拷卡窗口必须先松开 grab，
                        # 否则子窗/独立窗调用 lift() 会被 Tk 置为 withdrawn，表现为「卡死」
                        try:
                            dlg.grab_release()
                        except Exception:
                            pass
                        _lbl.config(text='正在导入素材库…（%d 个文件）' % len(_vids))
                        tag_mode = v_tag_mode.get()
                        use_tags = batch['tags'].strip()
                        if tag_mode != 'each':
                            # 整批标签 / 不打标：都走后台导入（probe 在子线程跑，窗口不卡）
                            _bt = use_tags if tag_mode == 'batch' else ''
                            self.import_batch_bg([(p2, _proj, '') for p2 in _vids],
                                                 '拷卡导入', _bt,
                                                 on_done=lambda a, t: logline('导入完成：%d / %d' % (a, t)))
                            _lbl.config(text='正在后台导入 %d 个文件（%s，可以继续用别的功能）…'
                                        % (len(_vids), self.IMPORT_MODE_NAME[tag_mode]))
                            return
                        n = self.import_batch([(p2, _proj, '') for p2 in _vids], '拷卡导入',
                                              no_dialog=False,
                                              notify=False, batch_tags=use_tags)
                        tip = ''
                        if tag_mode == 'each' and use_tags:
                            tip = '（本批标签已作为默认值带进逐条弹窗）'
                        elif tag_mode == 'each':
                            tip = '（逐条预览打标）'
                        _lbl.config(text='全部完成：导入 %d 条（共 %d 个视频文件）%s，可以点「取消」关闭本窗口'
                                    % (n, len(_vids), tip))
                        logline('导入完成：%d 条' % n)
                        # 导 0 条 / 少导了，必须说清楚原因，否则用户以为「拷完库是空的」
                        if n == 0:
                            logline('!! 没有任何记录入库。常见原因：')
                            logline('   · 打标弹窗里点了「不导入这个」或按 Esc 取消')
                            logline('   · 这些文件之前已经导入过（同路径不重复入库）')
                            logline('   · 文件在拷卡后被移动/删除')
                            logline('   可去「导入弹窗：开/关」切换后再拷一次，或直接「扫描文件夹」导入')
                        elif n < len(_vids):
                            logline('注意：%d 个文件没有入库（可能已存在或被跳过）' % (len(_vids) - n))
                        try:
                            btn_start.config(state='disabled', text='已完成')
                        except Exception:
                            pass
                    self._q.put((lambda r: self.root.after(100, run_import), None))

            threading.Thread(target=work, daemon=True).start()

        btn_start = SW.Button(btns, text='开始拷贝', command=start, bg=ACCENT, fg='white', relief='flat',
                              font=('Microsoft YaHei', 10), padx=20, pady=6, bd=0, cursor='hand2')
        btn_start.pack(side='right')
        SW.Button(btns, text='取消', command=lambda: (state.update({'cancel': True}), dlg.destroy()),
                  bg=BTN, fg=BTN_FG, relief='flat', font=('Microsoft YaHei', 10),
                  padx=16, pady=6, bd=0, cursor='hand2').pack(side='right', padx=8)


    # ---------- 预制标签管理 ----------
    def open_tag_manager(self):
        dlg = SW.Toplevel(self.root)
        dlg.title('管理预制标签')
        dlg.geometry('%dx%d+%d+%d' % (z(880), z(500), self.root.winfo_rootx() + z(100), self.root.winfo_rooty() + z(90)))
        dlg.configure(bg=BG)
        self.popup(dlg)
        bar = SW.Frame(dlg, bg=BG, height=48)
        bar.pack(side='bottom', fill='x', pady=6)
        bar.pack_propagate(False)
        work = [list(g) for g in self.tag_groups]   # [[name, [opts]], ...]

        left = SW.Frame(dlg, bg=PANEL, width=200)
        left.pack(side='left', fill='y')
        left.pack_propagate(False)
        SW.Label(left, text='分组', bg=PANEL, fg=DIM, font=('Microsoft YaHei', 9), anchor='w').pack(fill='x', padx=10, pady=(8, 4))
        glb = SW.Listbox(left, bg=BG, fg=FG, selectbackground=ACCENT, bd=0, font=('Microsoft YaHei', 10))
        glb.pack(fill='both', expand=True, padx=8, pady=(0, 6))

        right = SW.Frame(dlg, bg=BG)
        right.pack(side='left', fill='both', expand=True)
        SW.Label(right, text='选项', bg=BG, fg=DIM, font=('Microsoft YaHei', 9), anchor='w').pack(fill='x', padx=10, pady=(8, 4))
        olb = SW.Listbox(right, bg=BG, fg=FG, selectbackground=ACCENT, bd=0, font=('Microsoft YaHei', 10))
        olb.pack(fill='both', expand=True, padx=10, pady=(0, 6))

        def refresh_groups(sel=0):
            glb.delete(0, 'end')
            for g in work:
                glb.insert('end', g[0])
            if work:
                glb.selection_set(min(sel, len(work) - 1))
                refresh_opts()

        def refresh_opts(*_):
            olb.delete(0, 'end')
            s1 = glb.curselection()
            if not s1:
                return
            for o in work[s1[0]][1]:
                olb.insert('end', o)

        glb.bind('<<ListboxSelect>>', refresh_opts)

        def add_group():
            name = simpledialog.askstring('新建分组', '分组名（如：机型）', parent=dlg)
            if name:
                work.append([name.strip(), []])
                refresh_groups(len(work) - 1)

        def del_group():
            s1 = glb.curselection()
            if s1:
                del work[s1[0]]
                refresh_groups()

        def add_opt():
            s1 = glb.curselection()
            if not s1:
                return
            v = simpledialog.askstring('新建选项', '选项名（如：D-Log M）', parent=dlg)
            if v:
                work[s1[0]][1].append(v.strip())
                refresh_opts()

        def del_opt():
            s1, s2 = glb.curselection(), olb.curselection()
            if s1 and s2:
                del work[s1[0]][1][s2[0]]
                refresh_opts()

        def move(delta):
            s1 = glb.curselection()
            if not s1:
                return
            i = s1[0]
            j = i + delta
            if 0 <= j < len(work):
                work[i], work[j] = work[j], work[i]
                refresh_groups(j)

        def mk(t, c):
            SW.Button(bar, text=t, command=c, relief='flat', bg=BTN, fg=BTN_FG,
                      font=('Microsoft YaHei', 9), padx=8, pady=3, bd=0, cursor='hand2').pack(side='left', padx=4)
        mk('新建分组', add_group)
        mk('删除分组', del_group)
        mk('新建选项', add_opt)
        mk('删除选项', del_opt)
        mk('上移', lambda: move(-1))
        mk('下移', lambda: move(1))

        def save():
            old_groups = self.tag_groups
            self.tag_groups = [(g[0], g[1]) for g in work if g[0]]
            try:
                self.save_tag_groups()
            except Exception as e:
                self.tag_groups = old_groups      # 写库失败就退回内存，别只改界面
                log('save tag groups err %s' % e)
                messagebox.showerror('预制标签', '保存失败，未做任何改动：%s' % e)
                return
            dlg.destroy()
            if self.project:
                self.render_tagbar()
                self.load_items()

        SW.Button(bar, text='保存', command=save, bg='#238636', fg='white', relief='flat',
                  font=('Microsoft YaHei', 9), padx=18, pady=4, bd=0).pack(side='right', padx=(6, 14))
        SW.Button(bar, text='取消', command=dlg.destroy, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=18, pady=4, bd=0).pack(side='right')
        refresh_groups()

    # ---------- 多选 / 批量 ----------
    def toggle_multi(self):
        self.multi = not self.multi
        if not self.multi:
            self.selected.clear()
        self.refresh_selbar()
        self.render_items()

    def click_item(self, row):
        if self.multi:
            iid = row[0]
            if iid in self.selected:
                self.selected.discard(iid)
            else:
                self.selected.add(iid)
            self.refresh_selbar()
            # 只更新被点的那张卡片的描边，避免上百张卡整体重建（原来每点一下全量重绘）
            try:
                for c in self.cards:
                    if c['row'] and c['row'][0] == iid:
                        c['card'].config(highlightbackground=(
                            ACCENT if iid in self.selected else LINE))
                        break
            except Exception as e:
                log('click_item repaint err %s' % e)
        else:
            self.open_detail(row)

    def refresh_selbar(self):
        if self.multi and self.selected:
            self.sel_lbl.config(text=f'已选 {len(self.selected)} 条')
            self.selbar.pack(fill='x', before=self.canvas.master)
        else:
            self.selbar.pack_forget()

    def clear_selection(self):
        self.selected.clear()
        self.refresh_selbar()
        self.render_items()

    def open_batch_tag_preview(self, ids=None):
        """逐条预览打标：像拷卡后的预览框一样，边看大图/时间轴边打标。"""
        if self.page != 'items':
            messagebox.showinfo('批量打标', '请先进入某个项目，再批量打标。')
            return
        ids = list(ids or self.selected or [r[0] for r in self.items])
        if not ids:
            messagebox.showinfo('批量打标', '当前范围里没有素材。')
            return
        n = len(ids)
        i = 0
        changed = 0
        _undo_changes = []
        while i < n:
            row = self.con.execute(
                'SELECT id,path,name,project,grp,tags,note FROM items WHERE id=?', (ids[i],)).fetchone()
            if not row:
                i += 1
                continue
            res = self._batch_tag_one(row, i + 1, n)
            if res is None or res.get('close'):
                break
            if res.get('skip'):
                i += 1
                continue
            self.con.execute('UPDATE items SET tags=?, project=?, grp=?, note=? WHERE id=?',
                             (res['tags'], res['proj'], res['grp'], res['note'], row[0]))
            self.con.commit()
            _undo_changes.extend([(row[0], 'tags', row[5]), (row[0], 'project', row[3]),
                                  (row[0], 'grp', row[4]), (row[0], 'note', row[6])])
            changed += 1
            if res.get('all'):
                # 剩下的一律沿用当前设置
                for j in range(i + 1, n):
                    oldj = self.con.execute(
                        'SELECT project, grp, tags, note FROM items WHERE id=?', (ids[j],)).fetchone()
                    self.con.execute('UPDATE items SET tags=?, project=?, grp=?, note=? WHERE id=?',
                                     (res['tags'], res['proj'], res['grp'], res['note'], ids[j]))
                    if oldj:
                        _undo_changes.extend([(ids[j], 'project', oldj[0]), (ids[j], 'grp', oldj[1]),
                                              (ids[j], 'tags', oldj[2]), (ids[j], 'note', oldj[3])])
                    changed += 1
                self.con.commit()
                break
            i += 1
        if changed:
            self._push_undo('逐条打标', _undo_changes)
            self.load_items()
        messagebox.showinfo('批量打标', '已保存 %d 条%s' % (changed, '（其余沿用）' if changed else ''))

    def _batch_tag_one(self, row, idx, total):
        """单条预览打标窗口。返回 dict（next/skip/all/close + 字段值），关闭返回 {'close': True}。"""
        iid, path, name, proj, grp, tags, note = row
        res = {'close': True, 'skip': False, 'all': False,
               'proj': proj or '', 'grp': grp or '', 'tags': tags or '', 'note': note or ''}
        dlg = SW.Toplevel(self.root)
        dlg.title('批量打标 · 预览')
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = min(z(1180), sw - z(120)), min(z(760), sh - z(120))
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw - W) // 2, (sh - H) // 2 - z(20)))
        dlg.configure(bg=PANEL)
        self.popup(dlg)

        head = SW.Frame(dlg, bg=HEAD)
        head.pack(fill='x')
        SW.Label(head, text='批量打标 · 逐条预览', bg=HEAD, fg=FG,
                 font=('Microsoft YaHei', 11, 'bold')).pack(side='left', padx=z(20), pady=z(9))
        SW.Label(head, text='第 %d / %d 个' % (idx, total), bg=HEAD, fg=DIM,
                 font=('Microsoft YaHei', 10)).pack(side='right', padx=z(20))

        body = SW.Frame(dlg, bg=PANEL)
        body.pack(fill='both', expand=True, padx=z(16), pady=z(10))
        left = SW.Frame(body, bg=PANEL)
        left.pack(side='left', fill='both', expand=True)
        pvwrap = SW.Frame(left, bg='#05070a', height=460)
        pvwrap.pack(fill='x'); pvwrap.pack_propagate(False)
        pv = SW.Label(pvwrap, bg='#05070a', text='载入预览…', fg=DIM, font=('Microsoft YaHei', 10))
        pv.place(relx=0.5, rely=0.5, anchor='center')
        strip = SW.Label(left, bg=PANEL, text='', fg=DIM)
        strip.pack(pady=(z(8), 0))

        right = SW.Frame(body, bg=PANEL, width=430)
        right.pack(side='left', fill='y', padx=(z(16), 0))
        right.pack_propagate(False)
        SW.Label(right, text=name, bg=PANEL, fg=FG, font=('Microsoft YaHei', 10, 'bold'),
                 wraplength=z(410), justify='left', anchor='w').pack(fill='x', pady=(0, z(8)))

        def row_edit(label, val, width=4):
            f = SW.Frame(right, bg=PANEL)
            f.pack(fill='x', pady=z(2))
            SW.Label(f, text=label, bg=PANEL, fg=DIM, font=('Microsoft YaHei', 9),
                     width=width, anchor='w').pack(side='left')
            e = SW.Entry(f, bg=HEAD, fg=FG, insertbackground=FG, relief='flat',
                         highlightthickness=1, highlightbackground=LINE,
                         font=('Microsoft YaHei', 10))
            e.pack(side='left', fill='x', expand=True, ipady=z(3))
            e.insert(0, val or '')
            return e

        e_proj = row_edit('项目', proj)
        e_grp = row_edit('分组', grp)
        SW.Label(right, text='标签', bg=PANEL, fg=DIM, font=('Microsoft YaHei', 9),
                 anchor='w').pack(fill='x', pady=(z(8), z(2)))
        read_tags, picker = self.build_tag_picker(right, tags)
        picker.pack(fill='x')

        # 星级：和导入打标窗口一致，直接改库（这条已有 id，写就生效）
        try:
            _r0 = self.con.execute('SELECT COALESCE(rating,0) FROM items WHERE id=?',
                                   (row[0],)).fetchone()
            rate_v = int(_r0[0]) if _r0 else 0
        except Exception:
            rate_v = 0
        rst = {'v': rate_v}
        srow = SW.Frame(right, bg=PANEL)
        srow.pack(fill='x', pady=(z(8), 0))
        SW.Label(srow, text='评分', bg=PANEL, fg=DIM, font=('Microsoft YaHei', 9),
                 width=4, anchor='w').pack(side='left')
        _stars = []
        for _n in range(1, 6):
            _l = SW.Label(srow, text='★', bg=PANEL, fg=LINE,
                          font=('Microsoft YaHei', 15), cursor='hand2')
            _l.pack(side='left', padx=z(2))
            _stars.append(_l)

        def paint():
            for _i, _l in enumerate(_stars, 1):
                _l.config(fg='#f2cc60' if _i <= rst['v'] else '#3d444d')

        def pick(v):
            old_v = rst['v']
            rst['v'] = 0 if rst['v'] == v else v
            paint()
            try:
                self.con.execute('UPDATE items SET rating=?, touched=? WHERE id=?',
                                 (rst['v'], time.time(), row[0]))
                self.con.commit()
            except Exception as e:
                log('batch rating err %s' % e)
                rst['v'] = old_v          # 写库失败就把星星退回去，别让用户以为存上了
                paint()
                try:
                    messagebox.showerror('评分', '评分没写进去：%s' % e)
                except Exception:
                    pass

        for _n, _l in enumerate(_stars, 1):
            _l.bind('<Button-1>', lambda e, v=_n: pick(v))
        paint()

        e_note = row_edit('备注', note)

        # 预览加载：子线程只做重活，Tk 操作回主线程
        def preview_done(t):
            try:
                if not pv.winfo_exists():
                    return
                if not t:
                    pv.config(text='无法预览')
                    return
                im = Image.open(t).convert('RGB')
                im.thumbnail((z(760), z(450)))
                res['_pv_img'] = ImageTk.PhotoImage(im)
                pv.config(image=res['_pv_img'], text='')
            except Exception as e:
                log('batch preview err %s' % e)

        def strip_done(st):
            try:
                if not st or not strip.winfo_exists():
                    return
                im = Image.open(st).convert('RGB')
                im.thumbnail((z(760), z(120)))
                res['_strip_img'] = ImageTk.PhotoImage(im)
                strip.config(image=res['_strip_img'], text='')
            except Exception as e:
                log('batch strip err %s' % e)

        def build_strip():
            try:
                d = probe(path)[0] or 30
            except Exception:
                d = 30
            return filmstrip(path, d if 5 <= d <= 1800 else 30, n=4, wid=z(210))

        self.async_do(lambda: thumb(path, wid=z(700)), preview_done)
        self.async_do(build_strip, strip_done)
        # ---- 播放预览（与详情页同一套流式解码，画面贴到本窗口）----
        try:
            row_res = self.con.execute('SELECT res FROM items WHERE id=?', (iid,)).fetchone()[0]
        except Exception:
            row_res = ''
        play_fps = self._play_fps_for(row_res)
        ps = {'on': False, 'proc': None, 'gen': 0, 'q': None, 'after': None,
              't0': 0.0, 'frames': 0}

        def play_stop():
            ps['gen'] += 1
            ps['on'] = False
            if ps['after']:
                try:
                    dlg.after_cancel(ps['after'])
                except Exception:
                    pass
                ps['after'] = None
            p = ps['proc']
            ps['proc'] = None
            if p is not None:
                try:
                    p.kill()
                    p.wait(timeout=1)
                except Exception:
                    pass
                try:
                    CHILDREN.discard(p)
                except Exception:
                    pass
            stop_audio()
            try:
                btn_play.config(text='▶ 预览播放')
            except Exception:
                pass

        def play_pump(gen):
            if not ps['on'] or gen != ps['gen']:
                return
            frame = None
            try:
                while True:
                    frame = ps['q'].get_nowait()
            except queue.Empty:
                pass
            if frame is not None:
                try:
                    from io import BytesIO
                    im = Image.open(BytesIO(frame)).convert('RGB')
                    im.thumbnail((z(700), z(420)))
                    ps['img'] = ImageTk.PhotoImage(im)
                    if pv.winfo_exists():
                        pv.config(image=ps['img'], text='')
                    ps['frames'] += 1
                except Exception as e:
                    log('batch play frame err %s' % e)
            ps['after'] = dlg.after(20, lambda: play_pump(gen))

        def play_start():
            play_stop()
            if not path or not os.path.exists(path) or not FF:
                return
            ps['gen'] += 1
            gen = ps['gen']
            ps['q'] = queue.Queue(maxsize=4)
            args = [FF, '-nostdin', '-hide_banner', '-loglevel', 'error',
                    '-hwaccel', 'd3d11va', '-ss', '0', '-i', path,
                    '-an', '-vf', 'fps=%d,scale=%d:-2' % (play_fps, z(900)),
                    '-q:v', '5', '-f', 'image2pipe', '-vcodec', 'mjpeg', '-']
            try:
                proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL,
                                        creationflags=CREATE_NO_WINDOW if os.name == 'nt' else 0,
                                        bufsize=1 << 20)
            except Exception as e:
                log('batch play spawn err %s' % e)
                return
            ps['proc'] = proc
            CHILDREN.add(proc)
            ps['on'] = True
            ps['t0'] = time.time()
            ps['frames'] = 0
            try:
                btn_play.config(text='⏸ 暂停')
            except Exception:
                pass

            def reader():
                buf = b''
                try:
                    while True:
                        chunk = proc.stdout.read(65536)
                        if not chunk:
                            break
                        buf += chunk
                        while True:
                            a = buf.find(b'\xff\xd8')
                            if a < 0:
                                buf = buf[-2:]
                                break
                            b = buf.find(b'\xff\xd9', a + 2)
                            if b < 0:
                                break
                            fr = buf[a:b + 2]
                            buf = buf[b + 2:]
                            try:
                                ps['q'].put_nowait(fr)
                            except queue.Full:
                                try:
                                    ps['q'].get_nowait()
                                except Exception:
                                    pass
                                try:
                                    ps['q'].put_nowait(fr)
                                except Exception:
                                    pass
                except Exception as e:
                    log('batch play reader err %s' % e)
                finally:
                    try:
                        proc.stdout.close()
                    except Exception:
                        pass
            threading.Thread(target=reader, daemon=True).start()
            play_pump(gen)
            start_audio()

        def play_toggle():
            if ps['on']:
                play_stop()
            else:
                play_start()

        btn_play = SW.Button(pvwrap, text='▶ 预览播放', command=play_toggle, bg='#238636', fg='white',
                             relief='flat', font=('Microsoft YaHei', 9), padx=z(10), pady=z(2),
                             bd=0, cursor='hand2')
        btn_play.place(x=z(10), y=z(10))
        # 双击预览画面也能进/出播放
        for _w in (pvwrap, pv):
            _w.bind('<Double-Button-1>', lambda e: (play_toggle(), 'break')[1])

        aud = {'on': tk.BooleanVar(value=True), 'clip': None}

        def start_audio():
            if not aud['on'].get():
                return
            try:
                _d = self.con.execute('SELECT COALESCE(dur,0) FROM items WHERE id=?',
                                      (row[0],)).fetchone()
                dur0 = (_d[0] if _d else 0) or 60
            except Exception:
                dur0 = 60

            def work():
                return audio_wav(path, 0, min(dur0, 300))

            def done(w):
                try:
                    if not w:
                        return
                    if not dlg.winfo_exists():
                        return
                    if aud['clip'] is None:
                        aud['clip'] = AudioClip()
                    if aud['clip'].open(w):
                        aud['clip'].play(0)
                except Exception as e:
                    log('batch tag audio err %s' % e)
            self.async_do(work, done)

        def stop_audio():
            try:
                if aud['clip'] is not None:
                    aud['clip'].close()
                    aud['clip'] = None
            except Exception:
                pass

        SW.Checkbutton(pvwrap, text='声音', variable=aud['on'], bg='#05070a', fg=BTN_FG,
                       selectcolor=BTN, activebackground='#05070a',
                       activeforeground='white', bd=0, highlightthickness=0,
                       font=('Microsoft YaHei', 9)).place(x=z(120), y=z(10))

        foot = SW.Frame(dlg, bg=HEAD)
        foot.pack(fill='x', side='bottom')

        def grab():
            res['proj'] = e_proj.get().strip()
            res['grp'] = e_grp.get().strip()
            res['tags'] = read_tags().strip()
            res['note'] = e_note.get().strip()

        def finish(kind):
            play_stop()
            # 先写好返回值再销毁：tkwait 会在 destroy 时立刻返回，晚写就读到默认值了
            grab()
            res['close'] = (kind == 'close')
            res['skip'] = (kind == 'skip')
            res['all'] = (kind == 'all')
            res['_done'] = kind
            try:
                dlg.grab_release()
            except Exception:
                pass
            dlg.destroy()

        SW.Button(foot, text='保存并继续', command=lambda: finish('next'), bg=ACCENT, fg='white',
                  relief='flat', font=('Microsoft YaHei', 10), padx=z(18), pady=z(6), bd=0,
                  cursor='hand2').pack(side='right', padx=(z(6), z(18)), pady=z(9))
        SW.Button(foot, text='剩余全部套用（覆盖）', command=lambda: finish('all'), bg=BTN, fg=BTN_FG,
                  relief='flat', font=('Microsoft YaHei', 10), padx=z(16), pady=z(6), bd=0,
                  cursor='hand2').pack(side='right', padx=z(6), pady=z(9))
        SW.Button(foot, text='跳过这个', command=lambda: finish('skip'), bg=BTN, fg=BTN_FG,
                  relief='flat', font=('Microsoft YaHei', 10), padx=z(16), pady=z(6), bd=0,
                  cursor='hand2').pack(side='right', padx=z(6), pady=z(12))
        SW.Button(foot, text='关闭', command=lambda: finish('close'), bg=BTN, fg=BTN_FG,
                  relief='flat', font=('Microsoft YaHei', 10), padx=z(16), pady=z(6), bd=0,
                  cursor='hand2').pack(side='left', padx=z(18), pady=z(12))
        SW.Label(foot, text='Esc 关闭　Enter 保存并继续', bg=HEAD, fg=DIM,
                 font=('Microsoft YaHei', 8)).pack(side='left', padx=z(8))

        dlg.protocol('WM_DELETE_WINDOW', lambda: finish('close'))
        dlg.bind('<Destroy>', lambda e: play_stop() if e.widget is dlg else None)
        dlg.bind('<Escape>', lambda e: finish('close'))
        dlg.bind('<Return>', lambda e: finish('next'))

        def key_ok():
            w = dlg.focus_get()
            return not (w is not None and w.winfo_class() in ('Entry', 'TEntry'))

        def quick_tag(tag):
            try:
                cur = read_tags().strip()
                merged = self.merge_tags(cur, tag)
                want = [t.strip() for t in merged.replace('，', ',').split(',') if t.strip()]
                st = getattr(picker, '_state', {})
                for o, v in st.items():
                    v.set(o in want)
                ce = getattr(picker, '_custom', None)
                if ce is not None:
                    preset = set(st.keys())
                    ce.delete(0, 'end')
                    ce.insert(0, ','.join([t for t in want if t not in preset]))
            except Exception as e:
                log('batch quick tag err %s' % e)

        def bind_key(seq, fn):
            def handler(e):
                if not key_ok():
                    return None
                fn()
                return 'break'
            dlg.bind(seq, handler)

        for _n in range(1, 6):
            bind_key(str(_n), lambda v=_n: pick(v))
        bind_key('0', lambda: pick(0))
        bind_key('<space>', play_toggle)
        bind_key('p', lambda: quick_tag('精选'))
        bind_key('P', lambda: quick_tag('精选'))
        bind_key('x', lambda: quick_tag('废片'))
        bind_key('X', lambda: quick_tag('废片'))
        self.root.wait_window(dlg)
        return res if res.get('_done') else {'close': True}

    def open_batch_tag(self, preset=None):
        """批量打标：范围可选「选中的 / 当前筛选结果 / 整个项目」。"""
        if self.page != 'items':
            messagebox.showinfo('批量打标', '请先进入某个项目，再批量打标。')
            return
        sel_ids = list(self.selected)
        filtered = [r[0] for r in self.items]
        proj_ids = [r[0] for r in self.con.execute(
            "SELECT id FROM items WHERE COALESCE(project,'未分类')=?", (self.project,))]
        if not proj_ids:
            messagebox.showinfo('批量打标', '当前项目没有素材。')
            return

        dlg = SW.Toplevel(self.root)
        dlg.title('批量打标')
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = min(z(660), sw - z(120)), min(z(470), sh - z(120))
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw - W) // 2, (sh - H) // 2))
        dlg.configure(bg=BG)
        self.popup(dlg)

        SW.Label(dlg, text='批量打标', bg=BG, fg=FG,
                 font=('Microsoft YaHei', 13, 'bold')).pack(anchor='w', padx=z(18), pady=(z(14), z(2)))
        SW.Label(dlg, text='勾选要添加的标签；「追加」保留原有标签，取消勾选则整体覆盖',
                 bg=BG, fg=DIM, font=('Microsoft YaHei', 8)).pack(anchor='w', padx=z(18))

        # 范围
        scope = tk.IntVar(value=(1 if preset == 1 else (0 if sel_ids else 1)))
        box = SW.Frame(dlg, bg=BG)
        box.pack(fill='x', padx=z(18), pady=(z(8), z(4)))
        SW.Label(box, text='范围', bg=BG, fg=DIM, font=('Microsoft YaHei', 9)).pack(side='left', padx=(0, 8))

        def radio(text, val, n, enabled=True):
            rb = tk.Radiobutton(box, text='%s（%d 条）' % (text, n), variable=scope, value=val,
                                bg=BG, fg=BTN_FG if enabled else '#5b6572', selectcolor='#1f6feb',
                                activebackground=BG, activeforeground='white',
                                font=('Microsoft YaHei', 9), bd=0, highlightthickness=0,
                                state='normal' if enabled else 'disabled')
            rb.pack(side='left', padx=(0, 14))
        radio('选中的', 0, len(sel_ids), enabled=bool(sel_ids))
        radio('当前筛选结果', 1, len(filtered), enabled=bool(filtered))
        radio('整个项目', 2, len(proj_ids))

        # 标签选择器
        sw_box = SW.Frame(dlg, bg=BG)
        sw_box.pack(fill='x', padx=z(18), pady=(z(6), 0))
        read_tags, picker = self.build_tag_picker(sw_box, '')
        picker.pack(fill='x')

        SW.Frame(dlg, bg=BG).pack(fill='both', expand=True)   # 弹性空白
        v_append = tk.BooleanVar(value=True)
        SW.Checkbutton(dlg, text='追加（保留原有标签）', variable=v_append, bg=BG, fg=BTN_FG,
                       selectcolor='#1f6feb', activebackground=BG, activeforeground='white',
                       font=('Microsoft YaHei', 9), bd=0,
                       highlightthickness=0).pack(anchor='w', padx=z(18), pady=(z(6), 0))

        def apply():
            tags_v = read_tags().strip()
            if not tags_v and v_append.get():
                messagebox.showinfo('批量打标', '没有选择任何标签。')
                return
            ids = {0: sel_ids, 1: filtered, 2: proj_ids}.get(scope.get(), [])
            if not ids:
                messagebox.showinfo('批量打标', '这个范围里没有素材。')
                return
            newset = [t.strip() for t in tags_v.replace('，', ',').split(',') if t.strip()]
            n = 0
            _changes = []
            for iid in ids:
                row = self.con.execute('SELECT tags FROM items WHERE id=?', (iid,)).fetchone()
                if not row:
                    continue
                cur = [t.strip() for t in (row[0] or '').replace('，', ',').split(',') if t.strip()]
                final = cur + [t for t in newset if t not in cur] if v_append.get() else newset
                self.con.execute('UPDATE items SET tags=?, touched=? WHERE id=?',
                                 (','.join(final), time.time(), iid))
                _changes.append((iid, 'tags', row[0]))
                n += 1
            self.con.commit()
            self._push_undo('批量打标', _changes)
            log('batch tag: %d 条, 追加=%s, tags=%r' % (n, v_append.get(), tags_v))
            try:
                dlg.grab_release()
            except Exception:
                pass
            dlg.destroy()
            if self.selected:
                self.selected.clear()
                self.refresh_selbar()
            self.load_items()
            messagebox.showinfo('批量打标', '已为 %d 条素材%s标签' % (n, '追加' if v_append.get() else '覆盖'))

        bar = SW.Frame(dlg, bg=BG)
        bar.pack(fill='x', padx=z(18), pady=z(12))
        SW.Button(bar, text='应用', command=apply, bg='#238636', fg='white', relief='flat',
                  font=('Microsoft YaHei', 9), padx=z(18), pady=z(5), bd=0,
                  cursor='hand2').pack(side='right', padx=(z(6), 0))
        SW.Button(bar, text='取消', command=dlg.destroy, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=z(18), pady=z(5), bd=0,
                  cursor='hand2').pack(side='right')
        dlg.bind('<Escape>', lambda e: dlg.destroy())

    def batch_edit(self):
        if not self.selected:
            return
        dlg = SW.Toplevel(self.root)
        dlg.title(f'批量编辑 {len(self.selected)} 条')
        dlg.geometry('%dx%d+%d+%d' % (z(480), z(340), self.root.winfo_rootx() + z(180), self.root.winfo_rooty() + z(140)))
        dlg.configure(bg=BG)
        self.popup(dlg)
        fields = {}
        for label, val in (('标签', ''), ('备注', ''), ('项目', ''), ('分组', '')):
            f = SW.Frame(dlg, bg=BG)
            f.pack(fill='x', padx=14, pady=5)
            SW.Label(f, text=label, bg=BG, fg=DIM, font=('Microsoft YaHei', 9), width=10, anchor='w').pack(side='left')
            e = SW.Entry(f, bg=HEAD, fg=FG, insertbackground=FG, relief='flat', highlightthickness=1, highlightbackground=LINE, font=('Microsoft YaHei', 9))
            e.pack(side='left', fill='x', expand=True, ipady=3)
            e.insert(0, val)
            fields[label] = e
        SW.Label(dlg, text='留空的字段不修改；标签勾选「追加」会保留原标签', bg=BG, fg=DIM,
                 font=('Microsoft YaHei', 8), anchor='w').pack(fill='x', padx=14, pady=(2, 4))
        append_var = tk.BooleanVar(value=True)
        SW.Checkbutton(dlg, text='标签追加（不覆盖原有）', variable=append_var, bg=BG, fg=BTN_FG,
                       selectcolor=BTN, activebackground=BG, font=('Microsoft YaHei', 9),
                       anchor='w').pack(fill='x', padx=14)
        def save():
            tags = fields['标签'].get().strip()
            note = fields['备注'].get().strip()
            proj = fields['项目'].get().strip()
            grp = fields['分组'].get().strip()
            for iid in list(self.selected):
                cur = self.con.execute('SELECT tags,note,project,grp FROM items WHERE id=?', (iid,)).fetchone()
                if not cur:
                    continue
                ctags, cnote, cproj, cgrp = cur
                if tags:
                    if append_var.get():
                        merged = [t.strip() for t in (ctags or '').split(',') if t.strip()]
                        for t in [x.strip() for x in tags.split(',') if x.strip()]:
                            if t not in merged:
                                merged.append(t)
                        ntags = ','.join(merged)
                    else:
                        ntags = tags
                else:
                    ntags = ctags
                self.con.execute('UPDATE items SET tags=?,note=?,project=?,grp=? WHERE id=?',
                                 (ntags, note or cnote, proj or cproj, grp or cgrp, iid))
            self.con.commit()
            dlg.destroy()
            self.selected.clear()
            self.refresh_selbar()
            self.load_items()

        bar = SW.Frame(dlg, bg=BG)
        bar.pack(fill='x', side='bottom', pady=10)
        SW.Button(bar, text='保存', command=save, bg='#238636', fg='white', relief='flat',
                  font=('Microsoft YaHei', 9), padx=18, pady=4, bd=0).pack(side='right', padx=(6, 14))
        SW.Button(bar, text='取消', command=dlg.destroy, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=18, pady=4, bd=0).pack(side='right')

    def batch_cover(self):
        if not self.selected:
            return
        if len(self.selected) != 1:
            messagebox.showinfo('批量设封面', '请只选 1 条作为项目封面')
            return
        iid = list(self.selected)[0]
        row = self.con.execute('SELECT id,path,name,project FROM items WHERE id=?', (iid,)).fetchone()
        if not row:
            return
        proj = row[3] or '未分类'
        self.set_project_cover(proj, row[1])
        messagebox.showinfo('封面', f'已设为「{proj}」的封面')
        self.selected.clear()
        self.refresh_selbar()
        self.render_items()

    # ---------- 复制路径 / 打开文件夹 ----------
    def copy_path(self):
        if not self.cur:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(self.cur[1])
        messagebox.showinfo('复制路径', '完整路径已复制到剪贴板')

    def reveal(self, path=None):
        """在资源管理器里选中该文件。

        以前用 ['explorer', '/select,', path] 两个参数，Windows 经常忽略 /select，
        结果只打开「此电脑」或上次的文件夹，看起来就是「找不到这个素材」。
        改成单字符串 + 引号（explorer 的文档写法），并对文件不存在的情况给明确提示。
        """
        target = path or (self.cur[1] if self.cur else None)
        if not target:
            return
        target = os.path.normpath(target)

        if not os.path.exists(target):
            if is_offline(target):
                messagebox.showinfo(
                    '打开所在文件夹',
                    '%s 这块盘现在没连接。\n\n插上磁盘后可以直接定位；\n'
                    '如果素材已经搬到别处，用「工具 ▾ → 修复路径」改一下路径。' % drive_of(target))
                return
            parent = os.path.dirname(target)
            if parent and os.path.isdir(parent):
                try:
                    os.startfile(parent)
                except Exception as e:
                    log('reveal parent err %s' % e)
                messagebox.showwarning(
                    '打开所在文件夹',
                    '这个文件已经不在了：\n%s\n\n已打开它所在的文件夹。' % os.path.basename(target))
            else:
                messagebox.showwarning(
                    '打开所在文件夹',
                    '文件连同上层的文件夹都不存在了：\n%s\n\n可以点「清理失效」把它从库里移除（不删磁盘文件）。'
                    % target)
            return

        # 长路径（>255）explorer 会失败，先用 \\?\ 前缀试
        attempts = [target]
        if len(target) > 255 and not target.startswith('\\\\?\\'):
            attempts.insert(0, '\\\\?\\' + target)

        for t in attempts:
            try:
                subprocess.Popen('explorer /select,"%s"' % t)
                return
            except Exception as e:
                log('reveal select err %s' % e)

        # 兜底：打开父目录（至少不会没反应）
        try:
            os.startfile(os.path.dirname(target))
        except Exception as e:
            log('reveal fallback err %s' % e)
            messagebox.showerror('打开所在文件夹', '无法调起资源管理器：%s' % e)

    # ---------- 封面 & 菜单 ----------
    def project_cover(self, project):
        row = self.con.execute('SELECT cover FROM projects WHERE name=?', (project,)).fetchone()
        if row and row[0] and os.path.exists(row[0]):
            return row[0]
        # 优先挑一张「盘还在」的当封面，别让整卡因为首条在未连接的卡上而变成「无预览」
        cand = [r[0] for r in self.con.execute(
            "SELECT path FROM items WHERE COALESCE(project,'未分类')=? ORDER BY name LIMIT 40", (project,))]
        for cp in cand:
            try:
                if os.path.exists(cp):
                    return cp
            except Exception:
                pass
        return cand[0] if cand else None

    def set_project_cover(self, project, path):
        self.con.execute('INSERT INTO projects(name,cover) VALUES(?,?) ON CONFLICT(name) DO UPDATE SET cover=excluded.cover',
                         (project, path))
        self.con.commit()

    def item_menu(self, ev, row):
        log('item_menu id=%s' % (row[0],))
        m = SW.Menu(self.root, tearoff=0, bg=HEAD, fg=FG, activebackground=ACCENT,
                    activeforeground='white', bd=0)
        tagmenu = SW.Menu(m, tearoff=0, bg=HEAD, fg=FG, activebackground=ACCENT, activeforeground='white')
        cur_tags = [t.strip() for t in (row[5] or '').replace('，', ',').split(',') if t.strip()]
        for gname, opts in self.tag_groups:
            sub = SW.Menu(tagmenu, tearoff=0, bg=HEAD, fg=FG, activebackground=ACCENT, activeforeground='white')
            for o in opts:
                sub.add_command(label=('✓ ' if o in cur_tags else '   ') + o,
                                command=lambda oo=o, rr=row, c=cur_tags: self.toggle_tag(rr, oo, c))
            tagmenu.add_cascade(label=gname, menu=sub)
        m.add_cascade(label='加/去标签', menu=tagmenu)
        m.add_command(label='编辑标签 / 备注…', command=lambda: self.edit_meta(row))
        m.add_command(label='批量打标（逐条预览，当前筛选的 %d 条）…' % len(self.items),
                      command=lambda: self.open_batch_tag_preview())
        m.add_command(label='整批加同一标签（快速）…',
                      command=lambda: self.open_batch_tag(preset=1))
        proj = row[3] or '未分类'
        m.add_command(label=f'设为「{proj}」封面', command=lambda: self.set_cover_from_item(row))
        m.add_separator()
        m.add_command(label='复制路径', command=lambda: self.copy_to_clip(row[1]))
        m.add_command(label='在资源管理器中显示', command=lambda: self.reveal(row[1]))
        m.add_separator()
        m.add_command(label='播放', command=lambda: self.open_file_path(row[1]))
        m.add_command(label='重命名文件…', command=lambda: self.rename_row(row))
        m.add_command(label='移除（不删文件）', command=lambda: self.remove_row(row))
        try:
            m.tk_popup(ev.x_root, ev.y_root)
        finally:
            m.grab_release()

    def proj_menu(self, ev, project):
        m = SW.Menu(self.root, tearoff=0, bg=HEAD, fg=FG, activebackground=ACCENT,
                    activeforeground='white', bd=0)
        m.add_command(label='选择封面…', command=lambda: self.choose_cover(project))
        m.add_command(label='打开这个项目', command=lambda: self.show_items(project))
        m.add_separator()
        m.add_command(label='重命名项目…', command=lambda: self.rename_project(project))
        try:
            _arch = self.con.execute('SELECT COALESCE(archived,0) FROM projects WHERE name=?',
                                     (project,)).fetchone()
            _is_arch = bool(_arch and _arch[0])
        except Exception:
            _is_arch = False
        if _is_arch:
            m.add_command(label='恢复为「进行中」',
                          command=lambda: self.set_project_archived(project, False))
        else:
            m.add_command(label='标记为「往期」',
                          command=lambda: self.set_project_archived(project, True))
        try:
            m.tk_popup(ev.x_root, ev.y_root)
        finally:
            m.grab_release()

    def toggle_tag(self, row, tag, cur_tags):
        tags = [t for t in cur_tags if t != tag]
        if tag not in cur_tags:
            tags.append(tag)
        self.con.execute('UPDATE items SET tags=? WHERE id=?', (','.join(tags), row[0]))
        self.con.commit()
        self.load_items()

    def copy_to_clip(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        messagebox.showinfo('复制路径', '完整路径已复制到剪贴板')

    def set_cover_from_item(self, row):
        proj = row[3] or '未分类'
        self.set_project_cover(proj, row[1])
        messagebox.showinfo('封面', f'已把这条素材设为「{proj}」的封面')
        self.render_projects() if self.project == '' else None

    def choose_cover(self, project):
        rows = list(self.con.execute("SELECT path, name FROM items WHERE COALESCE(project,'未分类')=? ORDER BY name", (project,)))
        if not rows:
            messagebox.showinfo('选择封面', '该项目下没有素材')
            return
        dlg = SW.Toplevel(self.root)
        dlg.title(f'选择「{project}」的封面')
        dlg.geometry('%dx%d+%d+%d' % (z(560), z(420), self.root.winfo_rootx() + z(150), self.root.winfo_rooty() + z(100)))
        dlg.configure(bg=BG)
        self.popup(dlg)
        lb = SW.Listbox(dlg, bg=BG, fg=FG, selectbackground=ACCENT, bd=0,
                        font=('Microsoft YaHei', 9))
        lb.pack(fill='both', expand=True, padx=12, pady=(12, 8))
        for p_, n in rows:
            lb.insert('end', n)
        def ok():
            sel = lb.curselection()
            if not sel:
                return
            self.set_project_cover(project, rows[sel[0]][0])
            dlg.destroy()
            self.render_projects()
        bar = SW.Frame(dlg, bg=BG)
        bar.pack(fill='x', pady=(0, 12))
        SW.Button(bar, text='确定', command=ok, bg=ACCENT, fg='white', relief='flat',
                  font=('Microsoft YaHei', 9), padx=16, pady=4, bd=0).pack(side='right', padx=(6, 14))
        SW.Button(bar, text='取消', command=dlg.destroy, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=16, pady=4, bd=0).pack(side='right')

    def edit_meta(self, row):
        iid, path, name, proj, grp, tags, note = row[0], row[1], row[2], row[3], row[4], row[5], row[6]
        log('edit_meta open id=%s tags=%r' % (iid, tags))
        self._first_entry = None
        dlg = SW.Toplevel(self.root)
        dlg.title('编辑标签 / 备注')
        dlg.geometry('%dx%d+%d+%d' % (z(620), z(560), self.root.winfo_rootx() + z(180), self.root.winfo_rooty() + z(140)))
        dlg.configure(bg=BG)
        self.popup(dlg)
        SW.Label(dlg, text=name, bg=BG, fg=DIM, font=('Microsoft YaHei', 9), wraplength=500,
                 anchor='w', justify='left').pack(fill='x', padx=14, pady=(12, 2))
        SW.Label(dlg, text='勾选下面的预制标签，或在「自定义」里填自己的（逗号分隔）', bg=BG, fg=DIM,
                 font=('Microsoft YaHei', 8), anchor='w').pack(fill='x', padx=14, pady=(0, 8))
        read_tags, tag_box = self.build_tag_picker(dlg, tags)
        tag_box.pack(fill='x', padx=14, pady=(2, 6))

        fields = {}
        for label, val in (('备注', note), ('项目', proj), ('分组', grp)):
            f = SW.Frame(dlg, bg=BG)
            f.pack(fill='x', padx=14, pady=4)
            SW.Label(f, text=label, bg=BG, fg=DIM, font=('Microsoft YaHei', 9), width=5, anchor='w').pack(side='left')
            e = SW.Entry(f, bg=HEAD, fg=FG, insertbackground=FG, relief='flat', highlightthickness=1, highlightbackground=LINE, font=('Microsoft YaHei', 10))
            e.pack(side='left', fill='x', expand=True, ipady=4)
            e.insert(0, val or '')
            fields[label] = e
        state = {'done': False}

        def save(event=None):
            if state['done']:
                return
            try:
                vals = {k: e.get() for k, e in fields.items()}
                tags_v = read_tags().strip()
            except Exception as ex:
                log('read entries failed: %s' % ex)
                return
            state['done'] = True
            note_v = vals['备注'].strip()
            proj_v = vals['项目'].strip()
            grp_v = vals['分组'].strip()
            log('save id=%s tags=%r note=%r' % (iid, tags_v, note_v))
            try:
                self.con.execute('UPDATE items SET tags=?, note=?, project=?, grp=?, touched=? '
                                 'WHERE id=?',
                                 (tags_v, note_v, proj_v, grp_v, time.time(), iid))
                self.con.commit()
            except Exception as ex:
                log('db err %s' % ex)
            try:
                dlg.grab_release()
            except Exception:
                pass
            dlg.destroy()
            self.load_items()
        bar = SW.Frame(dlg, bg=BG)
        bar.pack(fill='x', side='bottom', pady=10)
        SW.Button(bar, text='保存', command=save, bg='#238636', fg='white', relief='flat',
                  font=('Microsoft YaHei', 9), padx=18, pady=4, bd=0).pack(side='right', padx=(6, 14))
        SW.Button(bar, text='取消', command=dlg.destroy, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=18, pady=4, bd=0).pack(side='right')
        dlg.bind('<Return>', save)
        dlg.bind('<Escape>', lambda e: dlg.destroy())
        try:
            fields['备注'].focus_set()
        except Exception:
            pass

    def rename_project(self, project):
        new = simpledialog.askstring('重命名项目', '新项目名', initialvalue=project)
        if not new or new == project:
            return
        exists = self.con.execute(
            "SELECT COUNT(*) FROM items WHERE COALESCE(project,'未分类')=?", (new,)).fetchone()[0]
        if exists:
            if not messagebox.askyesno(
                    '重命名项目',
                    '已经有「%s」这个项目（%d 条素材）。\n继续会把两条项目合并到一起，确定吗？'
                    % (new, exists)):
                return
        self.con.execute("UPDATE items SET project=? WHERE COALESCE(project,'未分类')=?", (new, project))
        self.con.execute('UPDATE projects SET name=? WHERE name=?', (new, project))
        self.con.commit()
        self.show_projects()

    def rename_row(self, row):
        old = row[1]
        new = simpledialog.askstring('重命名', '新文件名（含扩展名）', initialvalue=os.path.basename(old))
        if not new:
            return
        dst = os.path.join(os.path.dirname(old), new)
        if os.path.exists(dst):
            messagebox.showerror('重命名', '目标文件已存在')
            return
        try:
            os.rename(old, dst)
            self.con.execute('UPDATE items SET path=?,name=?,touched=? WHERE id=?',
                         (dst, new, time.time(), row[0]))
            self.con.commit()
            self.load_items()
        except Exception as e:
            messagebox.showerror('重命名失败', str(e))

    def remove_row(self, row):
        snap = self._snapshot_row(row[0])
        if not messagebox.askyesno('移除', '只从素材库移除，不删除磁盘文件。继续？\n（删错了可以 Ctrl+Z 撤销）'):
            return
        self.con.execute('DELETE FROM items WHERE id=?', (row[0],))
        self.con.commit()
        if snap:
            self._push_undo('移除记录', [('__restore__', snap[0], snap[1])])
        self.load_items()

    # ---------- 操作 ----------
    def scan_folder(self):
        d = filedialog.askdirectory(title='选择素材目录')
        if not d:
            return
        root_name = os.path.basename(d.rstrip('\\/'))
        cands = []
        walk_errors = []

        def _walk_err(err, _lst=walk_errors):
            _lst.append('%s（%s）' % (getattr(err, 'filename', '?'), getattr(err, 'strerror', err)))

        for base, _, files in os.walk(d, onerror=_walk_err):
            if '_workflow' in base:
                continue
            for f in files:
                if is_junk_name(f) or not f.lower().endswith(MEDIA_EXT):
                    continue
                p = os.path.abspath(os.path.join(base, f))
                if self.con.execute('SELECT 1 FROM items WHERE path=?', (p,)).fetchone():
                    continue
                segs = os.path.relpath(p, d).split(os.sep)
                if len(segs) >= 3:
                    proj, grp = segs[0], segs[1]
                elif len(segs) == 2:
                    proj, grp = segs[0], ''
                else:
                    proj, grp = root_name, ''
                proj = re.sub(r'^\d+_', '', proj).split('_')[0]
                grp = re.sub(r'^\d+_', '', grp).split('_')[0] if grp else ''
                cands.append((p, proj, grp))
        if walk_errors:
            log('scan walk errors: %s' % '; '.join(walk_errors[:5]))
        if not cands:
            extra = ('\n\n但有 %d 个目录读取失败（权限或掉盘），可能就漏在里面：\n%s'
                     % (len(walk_errors), '\n'.join(walk_errors[:3]))) if walk_errors else ''
            messagebox.showinfo('扫描导入', '这个目录下没有新的视频文件。' + extra)
            return
        if self.get_setting('scan_confirm', '1') == '1':
            cands = self._confirm_scan(cands)
            if cands is None:
                return
        if walk_errors:
            messagebox.showwarning('扫描导入',
                                   '有 %d 个目录读取失败，里面的文件没被扫描到：\n%s'
                                   % (len(walk_errors), '\n'.join(walk_errors[:5])))
        self.import_batch(cands, '扫描导入')

    def _confirm_scan(self, cands):
        """导入前把推断出来的项目/分组列出来，允许统一改。返回新 cands 或 None(取消)。"""
        dlg = SW.Toplevel(self.root)
        dlg.title('确认导入')
        sw_, sh_ = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = min(z(760), sw_ - z(160)), min(z(560), sh_ - z(160))
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw_ - W) // 2, (sh_ - H) // 2))
        dlg.configure(bg=BG)
        self.popup(dlg)

        SW.Label(dlg, text='确认本次导入（共 %d 个文件）' % len(cands), bg=BG, fg=FG,
                 font=('Microsoft YaHei', 12, 'bold')).pack(anchor='w', padx=z(16), pady=(z(12), z(2)))
        SW.Label(dlg, text='下面是根据目录名推断的项目/分组。可以统一改，也可以取消后自己建目录。',
                 bg=BG, fg=DIM, font=('Microsoft YaHei', 8)).pack(anchor='w', padx=z(16))

        box = tk.Text(dlg, height=12, bg=BG, fg=BTN_FG, relief='flat',
                      font=('Microsoft YaHei', 9), wrap='none', padx=z(8), pady=z(6))
        box.pack(fill='both', expand=True, padx=z(16), pady=(z(8), z(6)))
        for p, proj, grp in cands[:40]:
            box.insert('end', '%-38s  项目：%-14s  分组：%s\n'
                       % (os.path.basename(p)[:38], proj or '(空)', grp or '(空)'))
        if len(cands) > 40:
            box.insert('end', '…还有 %d 个\n' % (len(cands) - 40))
        box.config(state='disabled')

        row = SW.Frame(dlg, bg=BG)
        row.pack(fill='x', padx=z(16), pady=(0, z(6)))
        SW.Label(row, text='统一项目', bg=BG, fg=DIM, font=('Microsoft YaHei', 9),
                 width=8, anchor='w').pack(side='left')
        e_proj = SW.Entry(row, bg=HEAD, fg=FG, insertbackground=FG, relief='flat',
                          highlightthickness=1, highlightbackground=LINE,
                          font=('Microsoft YaHei', 9))
        e_proj.pack(side='left', fill='x', expand=True, ipady=3)
        counts = {}
        for _, proj, _g in cands:
            counts[proj] = counts.get(proj, 0) + 1
        top_proj = max(counts.items(), key=lambda kv: kv[1])[0] if counts else ''
        e_proj.insert(0, top_proj)

        SW.Label(dlg, text='统一分组（留空则沿用推断结果）', bg=BG, fg=DIM,
                 font=('Microsoft YaHei', 8)).pack(anchor='w', padx=z(16))
        e_grp = SW.Entry(dlg, bg=HEAD, fg=FG, insertbackground=FG, relief='flat',
                         highlightthickness=1, highlightbackground=LINE,
                         font=('Microsoft YaHei', 9))
        e_grp.pack(fill='x', padx=z(16), pady=(z(2), z(8)), ipady=3)

        out = {'v': None}

        def ok():
            proj = e_proj.get().strip()
            grp = e_grp.get().strip()
            out['v'] = [(p, proj or op, grp or og) for p, op, og in cands]
            try:
                dlg.grab_release()
            except Exception:
                pass
            dlg.destroy()

        def cancel():
            out['v'] = None
            try:
                dlg.grab_release()
            except Exception:
                pass
            dlg.destroy()

        bar = SW.Frame(dlg, bg=BG)
        bar.pack(fill='x', padx=z(16), pady=(0, z(12)))
        SW.Button(bar, text='开始导入', command=ok, bg='#238636', fg='white', relief='flat',
                  font=('Microsoft YaHei', 10), padx=z(16), pady=z(5), bd=0,
                  cursor='hand2').pack(side='right')
        SW.Button(bar, text='取消', command=cancel, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=z(14), pady=z(5), bd=0,
                  cursor='hand2').pack(side='right', padx=z(8))
        def mute_and_go():
            self.set_setting('scan_confirm', '0')
            ok()                    # 只关提示，本次照常导入
        SW.Button(bar, text='以后不再提示', command=mute_and_go, bg=BTN, fg=DIM,
                  relief='flat', font=('Microsoft YaHei', 8), padx=z(10), pady=z(5), bd=0,
                  cursor='hand2').pack(side='left')

        self.root.wait_window(dlg)
        return out['v']

    def add_files(self):
        ps = filedialog.askopenfilenames(
            title='添加素材',
            filetypes=[('媒体（视频/图片/RAW）', ' '.join('*' + e for e in MEDIA_EXT)),
                       ('视频', ' '.join('*' + e for e in VIDEO_EXT)),
                       ('图片', ' '.join('*' + e for e in IMAGE_EXT)),
                       ('全部文件', '*.*')])
        if not ps:
            return
        cands = [(p, os.path.basename(os.path.dirname(p)), '')
                 for p in ps
                 if not is_junk_name(os.path.basename(p))
                 and not self.con.execute('SELECT 1 FROM items WHERE path=?',
                                          (os.path.abspath(p),)).fetchone()]
        self.import_batch(cands, '添加导入')

    def upsert(self, path, proj, grp, tags='', note='', rating=None):
        path = os.path.abspath(path)
        if is_junk_name(os.path.basename(path)):
            return False
        if self.con.execute('SELECT 1 FROM items WHERE path=?', (path,)).fetchone():
            return False
        dur, res, fps, codec = probe(path)
        cam = camera_meta(path)
        if cam['rating'] > 0:
            rating = cam['rating']          # 机内评分优先（用户要求覆盖）
        try:
            st = os.stat(path)
        except Exception:
            return False
        self.con.execute('INSERT INTO items(path,name,project,grp,tags,note,dur,res,fps,codec,size,mtime,'
                         'added,vol,rating,cam_rating,cam_label,camera) '
                         'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                         (path, os.path.basename(path), proj, grp, tags, note, dur, res, fps, codec,
                          st.st_size, st.st_mtime, time.time(), volume_serial(path),
                          int(rating or 0), int(cam['rating']), cam['label'], cam['model']))
        self.con.commit()
        return True

    def import_batch_bg(self, cands, title='导入', batch_tags='', on_done=None, notify=False):
        """不弹逐条打标时的后台导入：probe（ffmpeg，慢）放子线程，主线程只写库。"""
        items = []
        for p_, proj_, grp_ in cands:
            p_ = os.path.abspath(p_)
            if is_junk_name(os.path.basename(p_)):
                continue
            items.append((p_, proj_, grp_))
        if not items:
            if on_done:
                on_done(0, 0)
            return

        def work():
            out = []
            for idx, (p_, proj_, grp_) in enumerate(items):
                try:
                    dur, res, fps, codec = probe(p_)
                    st = os.stat(p_)
                    cam = camera_meta(p_)
                    dh = image_dhash(p_) if kind_of(p_) in ('image', 'raw') else ''
                    out.append((p_, proj_, grp_, dur, res, fps, codec,
                                st.st_size, st.st_mtime, cam, dh))
                except Exception as e:
                    log('bg import probe err %s: %s' % (os.path.basename(p_), e))
                if idx % 5 == 0:
                    self._bg_progress(title, idx + 1, len(items))
            return out

        def done(rows):
            added = 0
            skipped = 0
            try:
                all_paths = [r_[0] for r_ in (rows or [])]
                exist = set()
                for k in range(0, len(all_paths), 400):
                    chunk = all_paths[k:k + 400]
                    exist.update(x[0] for x in self.con.execute(
                        'SELECT path FROM items WHERE path IN (%s)'
                        % ','.join('?' * len(chunk)), chunk))
                for (p_, proj_, grp_, dur, res, fps, codec, size, mtime, cam, _dh) in (rows or []):
                    if p_ in exist:
                        skipped += 1
                        continue
                    _r = int(cam.get('rating') or 0) if isinstance(cam, dict) else 0
                    self.con.execute(
                        'INSERT INTO items(path,name,project,grp,tags,note,dur,res,fps,codec,'
                        'size,mtime,added,vol,rating,cam_rating,cam_label,camera,dhash) '
                        'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                        (p_, os.path.basename(p_), proj_, grp_, batch_tags, '', dur, res, fps,
                         codec, size, mtime, time.time(), volume_serial(p_), _r, _r,
                         (cam.get('label') or '') if isinstance(cam, dict) else '',
                         (cam.get('model') or '') if isinstance(cam, dict) else '', _dh))
                    added += 1
                self.con.commit()
            except Exception as e:
                log('bg import insert err %s' % e)
                try:
                    self.con.rollback()
                except Exception:
                    pass
                messagebox.showerror(title, '写入数据库失败：%s' % e)
            log('%s bg: added %d skipped %d' % (title, added, skipped))
            try:
                if self.page == 'items':
                    self.load_items()
                else:
                    self.render_projects()
            except Exception:
                pass
            self._bg_progress(title, len(items), len(items), done_msg=(added, skipped))
            if notify:
                try:
                    messagebox.showinfo(title, '导入完成：入库 %d 条%s'
                                        % (added, ('，跳过 %d 条（已存在或读取失败）' % skipped)
                                           if skipped else ''))
                except Exception:
                    pass
            if on_done:
                on_done(added, len(items))

        self.async_do(work, done)

    def _bg_progress(self, title, done, total, done_msg=None):
        try:
            if done_msg is not None:
                added, skipped = done_msg
                self._hint('%s：入库 %d 条（跳过 %d）' % (title, added, skipped))
            else:
                self._hint('%s：正在处理 %d/%d…' % (title, done, total))
        except Exception:
            pass

    def import_batch(self, cands, title='导入', no_dialog=False, notify=True, parent=None,
                     batch_tags=''):
        """cands: [(path, proj, grp)]，按设置决定是否逐条弹窗预览打标签。"""
        if not cands:
            if notify:
                messagebox.showinfo(title, '没有新素材')
            else:
                log('%s: 没有新素材' % title)
            return 0
        mode = 'none' if no_dialog else self.import_mode()
        if mode in ('batch', 'none'):
            tags = ''
            if mode == 'batch':
                tags = batch_tags or self.ask_batch_tags(parent)
                if tags is None:
                    return 0            # 用户在「整批标签」窗口点了取消导入
            self.import_batch_bg(cands, title, tags, notify=notify, on_done=None)
            return 0
        enabled = True
        last_tags, last_note = '', ''
        added = 0
        last_proj = ''
        t0 = time.time()
        new_ids = []
        i = 0
        skipped = 0
        cancelled_at = None
        while i < len(cands):
            path, proj, grp = cands[i]
            if enabled and kind_of(path) == 'video':
                res = self.preview_tag_dialog(path, proj, grp, i + 1, len(cands),
                                              last_tags or batch_tags, parent=parent)
                if res is None:
                    rest = len(cands) - i
                    log('import cancelled at %d/%d' % (i + 1, len(cands)))
                    cancelled_at = (i + 1, rest)
                    break
                if res.get('skip'):
                    skipped += 1        # 用户选「不导入这个」：确实不入库，但要记账
                    i += 1
                    continue
                if res.get('skip_tags'):
                    # 本次不逐条打标：当前及剩余文件按原项目/分组直接入库
                    log('import skip tagging at %d/%d' % (i + 1, len(cands)))
                    while i < len(cands):
                        p2, pr2, gr2 = cands[i]
                        if self.upsert(p2, pr2, gr2):
                            added += 1
                        i += 1
                    break
                proj, grp = res['proj'], res['grp']
                last_tags, last_note = res['tags'], res['note']
                if self.upsert(path, proj, grp, last_tags, last_note, res.get('rating')):
                    added += 1
                    last_proj = proj
                    _r = self.con.execute('SELECT id FROM items WHERE path=?',
                                          (os.path.abspath(path),)).fetchone()
                    if _r:
                        new_ids.append(_r[0])
                if res.get('apply_all') or res.get('no_more'):
                    i += 1
                    while i < len(cands):
                        p2, pr2, gr2 = cands[i]
                        if self.upsert(p2, proj, grp, last_tags, last_note, res.get('rating')):
                            added += 1
                            last_proj = proj
                            _r = self.con.execute('SELECT id FROM items WHERE path=?',
                                                  (os.path.abspath(p2),)).fetchone()
                            if _r:
                                new_ids.append(_r[0])
                        i += 1
                    if res.get('no_more'):
                        self.set_setting('import_dialog', '0')
                    break
            else:
                if self.upsert(path, proj, grp, batch_tags):
                    added += 1
                    last_proj = proj
                    _r = self.con.execute('SELECT id FROM items WHERE path=?',
                                          (os.path.abspath(path),)).fetchone()
                    if _r:
                        new_ids.append(_r[0])
                else:
                    skipped += 1        # 已存在 / 无效文件：账要对得上
            i += 1
        if cancelled_at and notify:
            messagebox.showinfo('导入已取消',
                                '在第 %d/%d 个文件处取消，剩余 %d 个没有导入。\n'
                                '可以再扫描一次那个目录，已导入的会自动跳过。'
                                % (cancelled_at[0], len(cands), cancelled_at[1]))
        if skipped and notify:
            messagebox.showinfo('导入完成', '入库 %d 条，有 %d 条按「不导入这个」跳过了。'
                                % (added, skipped))
        # 这批里没打标的素材 → 提示去选片网格（按实际插入的 id，别用墙钟判断）
        img_ids = [i for i in new_ids if i]
        if img_ids and not no_dialog and self.get_setting('grid_after_import', '1') == '1':
            if messagebox.askyesno('导入完成', '这批有 %d 个素材还没打标。\n现在进入「选片网格」批量打标吗？'
                                   % len(img_ids)):
                self.open_grid(img_ids)
                return added
        # 导入完直接进刚写入的项目，别让人再猜「这批去哪了」
        if added and last_proj:
            self.show_items(last_proj)
        else:
            self.show_projects()
        if notify:
            messagebox.showinfo(title, f'导入 {added} 条')
        else:
            log('%s: 导入 %d 条' % (title, added))
        return added

    def prune(self):
        """清理「文件确实被删」的记录；盘没插 / 盘符被别的盘占用 的一律保留。"""
        rows = self.con.execute('SELECT id, path, COALESCE(vol,"") FROM items').fetchall()
        gone, offline = [], []
        for i, p, vol in rows:
            if os.path.exists(p):
                continue
            if is_offline(p):
                offline.append(i)
                continue
            # 盘符在、文件不在：如果记录的卷序列号和当前这颗盘不一致，
            # 说明是「盘符被别的盘占用」，原来的盘没插 —— 绝对不能删
            if vol and vol_state(p, vol) == 'mismatch':
                offline.append(i)
                continue
            # 没记过卷序列号的老记录分不清「真删了」还是「盘符被别的盘占了」：
            # 拿父目录当判据——父目录还在说明盘就是原来那颗，文件确实被删；
            # 父目录也没了，多半是盘符被占用，保守保留
            if not vol:
                if os.path.isdir(os.path.dirname(p)):
                    gone.append(i)
                else:
                    offline.append(i)
                continue
            gone.append(i)
        if not gone:
            if offline:
                messagebox.showinfo(
                    '清理失效',
                    '没有失效记录。\n\n另有 %d 条记录在未连接的磁盘上（如 E: / F:），已保留——\n'
                    '插上磁盘即可恢复，或先用「修复路径」改到新位置。' % len(offline))
            else:
                messagebox.showinfo('清理失效', '没有失效记录')
            return
        extra = ('\n\n另有 %d 条在未连接的磁盘上，**已保留**（插上盘自动恢复）。' % len(offline)) if offline else ''
        if not messagebox.askyesno('清理失效', f'有 {len(gone)} 条记录的文件已不存在，从库中移除？{extra}'):
            return
        # 删除前先备份库，并把整行快照压进撤销栈（Ctrl+Z 能插回来）
        try:
            bdir = os.path.join(APP_DIR, 'backup')
            os.makedirs(bdir, exist_ok=True)
            shutil.copy2(DB, os.path.join(bdir, 'media-%s-before-prune.db'
                                          % time.strftime('%Y%m%d-%H%M%S')))
        except Exception as e:
            log('prune backup failed: %s' % e)
            if not messagebox.askyesno('清理失效',
                                       '备份数据库失败（%s）。\n仍然继续删除吗？\n'
                                       '继续的话这批记录将无法恢复。' % e):
                return
        snaps = []
        for i in gone:
            sn = self._snapshot_row(i)
            if sn:
                snaps.append(('__restore__', sn[0], sn[1]))
        if snaps:
            self._push_undo('清理失效', snaps)
        try:
            self.con.executemany('DELETE FROM items WHERE id=?', [(i,) for i in gone])
            self.con.commit()
        except Exception as e:
            log('prune delete failed: %s' % e)
            try:
                self.con.rollback()
            except Exception:
                pass
            messagebox.showerror('清理失效', '删除失败，未做任何改动：%s' % e)
            return
        log('prune: removed %d, kept %d offline/mismatch' % (len(gone), len(offline)))
        messagebox.showinfo('清理失效',
                            '已从库中移除 %d 条记录（文件本来就不在了）。\n'
                            '按 Ctrl+Z 可以恢复。%s'
                            % (len(gone), ('\n\n另有 %d 条缺盘/卷不符记录已保留。' % len(offline))
                               if offline else ''))
        self.show_projects()

    def open_file_path(self, path):
        """用系统默认播放器打开；文件不在时说清楚原因，别抛异常。"""
        if not path or not os.path.exists(path):
            if path and is_offline(path):
                messagebox.showinfo('播放', '%s 未连接，插上磁盘再试。' % drive_of(path))
            else:
                messagebox.showwarning('播放', '文件不存在：\n%s' % (path or '（空路径）'))
            return
        try:
            os.startfile(path)
        except Exception as e:
            log('open_file err %s' % e)
            messagebox.showerror('播放', '打不开这个文件：%s' % e)

    def open_file(self):
        if self.cur:
            os.startfile(self.cur[1])

    def rename(self):
        if not self.cur:
            return
        old = self.cur[1]
        new = simpledialog.askstring('重命名', '新文件名（含扩展名）', initialvalue=os.path.basename(old))
        if not new:
            return
        dst = os.path.join(os.path.dirname(old), new)
        if os.path.exists(dst):
            messagebox.showerror('重命名', '目标文件已存在')
            return
        try:
            os.rename(old, dst)
            self.con.execute('UPDATE items SET path=?,name=?,touched=? WHERE id=?',
                         (dst, new, time.time(), self.cur[0]))
            self.con.commit()
            self.load_items()
            self.show_items()
        except Exception as e:
            messagebox.showerror('重命名失败', str(e))

    def remove(self):
        if not self.cur:
            return
        snap = self._snapshot_row(self.cur[0])
        if not messagebox.askyesno('移除', '只从素材库移除，不删除磁盘文件。继续？\n（删错了可以 Ctrl+Z 撤销）'):
            return
        self.con.execute('DELETE FROM items WHERE id=?', (self.cur[0],))
        self.con.commit()
        if snap:
            self._push_undo('移除记录', [('__restore__', snap[0], snap[1])])
        self.cur = None
        self.show_items()

    # ---------- 评分 / 键盘 ----------
    def _find_idx(self, iid):
        for i, r in enumerate(self.items):
            if r[0] == iid:
                return i
        return -1

    def set_rating(self, iid, val):
        val = max(0, min(5, int(val)))
        old = self.con.execute('SELECT COALESCE(rating,0) FROM items WHERE id=?', (iid,)).fetchone()
        old = old[0] if old else 0
        self.con.execute('UPDATE items SET rating=?, touched=? WHERE id=?',
                         (val, time.time(), iid))
        self.con.commit()
        if old != val:
            self._push_undo('评分', [(iid, 'rating', old)])
        idx = self._find_idx(iid)
        if idx < 0:
            return
        r = list(self.items[idx])
        r[14] = val
        self.items[idx] = tuple(r)
        for c in self.cards:
            if c['idx'] == idx:
                c['card'].star_lbl.config(text=('★' * val + '☆' * (5 - val)) if val else '')
        if self.page == 'detail' and self.cur and self.cur[0] == iid:
            cur = list(self.cur)
            cur[14] = val
            self.cur = tuple(cur)
            self._refresh_detail_rating(val)
        if self.page == 'items' and self.rating_filter:
            self.load_items()

    def _refresh_detail_rating(self, rating):
        txt = self.d_info.cget('text')
        stars = ('★' * rating + '☆' * (5 - rating)) if rating else '未评分'
        txt = re.sub(r'评分　　.*?(?=\n)', '评分　　' + stars, txt, count=1)
        self.d_info.config(text=txt)

    def _status_of(self, tags):
        have = [t.strip() for t in (tags or '').replace('，', ',').split(',') if t.strip()]
        return have

    def set_status(self, iid, tag):
        row = self.con.execute('SELECT tags FROM items WHERE id=?', (iid,)).fetchone()
        if not row:
            return
        have = [t for t in self._status_of(row[0]) if t not in ('精选', '废片')]
        if tag:
            have.append(tag)
        nt = ','.join(have)
        if nt == (row[0] or ''):
            return
        self.con.execute('UPDATE items SET tags=?, touched=? WHERE id=?', (nt, time.time(), iid))
        self.con.commit()
        self._push_undo('状态标签', [(iid, 'tags', row[0])])
        idx = self._find_idx(iid)
        if idx < 0:
            return
        r = list(self.items[idx])
        r[5] = nt
        self.items[idx] = tuple(r)
        for c in self.cards:
            if c['idx'] == idx:
                show = ' '.join('#' + t for t in nt.split(',') if t)[:40]
                c['card'].tag_lbl.config(text=show)
        if self.page == 'detail' and self.cur and self.cur[0] == iid:
            cur = list(self.cur)
            cur[5] = nt
            self.cur = tuple(cur)
            self.d_info.config(text=re.sub(r'标签　　.*?(?=\n)', '标签　　' + (nt or '—'),
                                           self.d_info.cget('text'), count=1))
        # 素材页开着标签筛选时刷新一次，保持列表一致
        if self.page == 'items' and self.tag_filter:
            self.load_items()

    def _kb_target_id(self):
        if self.page == 'detail' and self.cur:
            return self.cur[0]
        if self.page == 'items' and self.items:
            i = max(0, min(self.kb_idx, len(self.items) - 1))
            return self.items[i][0]
        return None

    def _key_rate(self, ev, n):
        if self._typing() or self.page not in ('items', 'detail'):
            return
        iid = self._kb_target_id()
        if iid:
            self.set_rating(iid, n)
            self.kb_active = True
        return 'break'

    def _key_status(self, ev, tag):
        if self._typing() or self.page not in ('items', 'detail'):
            return
        iid = self._kb_target_id()
        if not iid:
            return
        row = self.con.execute('SELECT tags FROM items WHERE id=?', (iid,)).fetchone()
        cur = [t for t in (row[0] or '').replace('，', ',').split(',') if t]
        self.set_status(iid, '' if tag in cur else tag)   # 再按一次 = 取消
        return 'break'

    def _update_sound_btn(self):
        try:
            self.btn_sound.config(
                text=('🔊 预览有声音' if self.audio_on else '🔇 预览静音（点开启）'),
                fg=('#7ee787' if self.audio_on else '#8b949e'))
        except Exception:
            pass

    def toggle_sound(self):
        self.audio_on = not self.audio_on
        self.set_setting('preview_sound', '1' if self.audio_on else '0')
        self._update_sound_btn()
        if not self.audio_on:
            self.audio.stop()
        elif self.d_playing:
            self._start_audio(self.d_time)

    def _start_audio(self, t):
        """后台抽音轨（首次慢），好了再 seek 到 t 播放；生成号变了就丢弃。"""
        if not self.audio_on or not self.d_path:
            return
        path = self.d_path
        gen = self._play_gen
        long_clip = bool(self.d_dur and self.d_dur > 600)
        win_start = (max(0.0, (int(t) // 300) * 300.0) if long_clip else 0.0)
        win_len = 600 if long_clip else 3600
        self._audio_win = (win_start, win_start + win_len)

        try:
            self.tl_status.config(text='正在抽取音轨…')
        except Exception:
            pass

        def work():
            return audio_wav(path, win_start, win_len)

        def done(wav):
            if gen != self._play_gen or not self.audio_on:
                return
            try:
                if not self.root.winfo_exists():
                    return
            except Exception:
                return
            if not wav:
                try:
                    self.audio.close()
                    self.tl_status.config(text='这条没有音轨')
                except Exception:
                    pass
                return
            if self.audio.open(wav):
                self.audio.play(int(max(0.0, t - win_start) * 1000))

        self.async_do(work, done)

    def _step_item(self, delta):
        """详情页翻到上/下一条（只在本项目当前筛选结果里走）。"""
        if not self.cur or not self.items:
            return
        cur_id = self.cur[0]
        idx = next((i for i, r in enumerate(self.items) if r[0] == cur_id), -1)
        if idx < 0:
            return
        nxt = idx + delta
        if 0 <= nxt < len(self.items):
            self.kb_idx = nxt
            self.open_detail(self.items[nxt])
            self._hint('第 %d / %d 条' % (nxt + 1, len(self.items)))

    def prev_item(self):
        self._step_item(-1)

    def next_item(self):
        self._step_item(1)

    def _on_arrow(self, ev, dx, dy):
        if self._typing():
            return
        if self.page == 'detail':
            if dx:
                return self._key_step(ev, dx)
            return
        if self.page != 'items' or not self.items:
            return 'break'
        cols = max(1, self.cols)
        i = max(0, min(self.kb_idx, len(self.items) - 1))
        row, col = divmod(i, cols)
        if dx:
            i2 = i + dx
            if 0 <= i2 < len(self.items):
                i = i2
        if dy:
            i2 = i + dy * cols
            if 0 <= i2 < len(self.items):
                i = i2
        if i != self.kb_idx:
            old = self.kb_idx
            self.kb_idx = i
            self.kb_active = True
            try:
                self._ensure_rendered(i)     # 目标条目可能还没渲染（分页只画了前 120 张）
            except Exception as e:
                log('kb ensure err %s' % e)
            for c in self.cards:
                if c['idx'] == old:
                    c['card'].config(highlightbackground=ACCENT if self.items[old][0] in self.selected else LINE)
                if c['idx'] == i:
                    c['card'].config(highlightbackground='#58a6ff')
                    self._scroll_to_card(c['card'])
        else:
            self.kb_active = True
            for c in self.cards:
                if c['idx'] == i:
                    c['card'].config(highlightbackground='#58a6ff')
        return 'break'

    def _scroll_to_card(self, card):
        try:
            self.inner.update_idletasks()
            total = max(1, self.inner.winfo_height())
            y = card.winfo_y()
            view = self.canvas.yview()
            top = view[0] * total
            bottom = view[1] * total
            if y < top + 10:
                self.canvas.yview_moveto(max(0.0, (y - 20) / total))
            elif y + card.winfo_height() > bottom - 10:
                self.canvas.yview_moveto(min(1.0, (y + card.winfo_height() - (bottom - top) + 20) / total))
        except Exception as e:
            log('scroll err %s' % e)

    def _key_open(self, ev):
        if self._typing():
            return
        if self.page == 'items' and self.items:
            self.open_detail(self.items[max(0, min(self.kb_idx, len(self.items) - 1))])
            return 'break'
        if self.page == 'projects':
            return 'break'

    def _key_space(self, ev):
        if self.page != 'detail' or self._typing():
            return
        self.toggle_play()
        return 'break'

    def _key_escape(self, ev):
        if self._typing():
            return
        if self.page == 'detail':
            self.show_items()
            return 'break'
        if self.page == 'items':
            self.show_projects()
            return 'break'

    # ---------- 修复失效路径 ----------
    def _usb_watch(self):
        """每 8 秒看一眼有没有新插进来的 U 盘库，有就问一次。"""
        try:
            if any(isinstance(w, tk.Toplevel) and w.winfo_exists() for w in self.root.winfo_children()):
                return self.root.after(8000, self._usb_watch)   # 有弹窗时先不打扰
            # 扫盘会阻塞（慢 U 盘/网络盘可达数秒），放子线程，结果回主线程再弹窗
            self.async_do(find_usb_libs, self._usb_offer)
        except Exception as e:
            log('usb watch err %s' % e)
        self.root.after(8000, self._usb_watch)

    def _usb_offer(self, libs):
        """_usb_watch 的结果回调（主线程）：有新库就问一次。"""
        try:
            if not libs:
                return
            try:
                seen = set(json.loads(self.get_setting('usb_seen', '[]') or '[]'))
            except Exception:
                seen = set()
            for info in libs:
                key = '%s|%s|%d|%d' % (info['drive'], info['name'],
                                       int(info['last']), int(info['items']))
                if key in seen:
                    continue
                if self.get_setting('usb_quiet', '0') == '1':
                    break
                if messagebox.askyesno(
                        '发现 U 盘素材库',
                        '检测到 U 盘里的素材库：\n\n%s\n%d 条素材 · %d 个项目\n\n'
                        '要用桌面版把它加入「我的U盘」索引吗？\n（只读，不会改动 U 盘上的库）'
                        % (info['root'], info['items'], info['projects'])):
                    seen.add(key)
                    self.set_setting('usb_seen', json.dumps(sorted(seen)))
                    self.open_usb()
                    break
                seen.add(key)
                self.set_setting('usb_seen', json.dumps(sorted(seen)))
        except Exception as e:
            log('usb offer err %s' % e)

    def open_usb(self):
        """「我的U盘」：只读索引 U 盘里的便携库（项目 / 缩略图 / 标签）。"""
        try:
            self.set_setting('guide_usb_done', 1)
        except Exception:
            pass
        libs = find_usb_libs()
        if not libs:
            messagebox.showinfo(
                '我的U盘',
                '没找到 U 盘里的素材库。\n\n我会在这些位置找：\n'
                '  <盘符>\\台风素材库U盘版\\portable.txt\n'
                '  <盘符>\\台风素材库\\portable.txt\n\n'
                '把便携版整个文件夹拷到 U 盘根目录，插上后会自动发现。')
            return

        dlg = SW.Toplevel(self.root)
        dlg.title('我的U盘')
        sw_, sh_ = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = min(z(1180), sw_ - z(100)), min(z(760), sh_ - z(100))
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw_ - W) // 2, (sh_ - H) // 2))
        dlg.configure(bg=BG)
        self.popup(dlg)

        head = SW.Frame(dlg, bg=HEAD)
        head.pack(fill='x')
        SW.Label(head, text='我的U盘', bg=HEAD, fg=FG,
                 font=('Microsoft YaHei', 12, 'bold')).pack(side='left', padx=z(16), pady=z(10))
        state = {'lib': libs[0], 'proj': '', 'reader': None}

        def put_status(t):
            try:
                st_lbl.config(text=t)
            except Exception:
                pass

        st_lbl = SW.Label(head, text='', bg=HEAD, fg=DIM,
                          font=('Microsoft YaHei', 8))
        st_lbl.pack(side='right', padx=z(16))

        librow = SW.Frame(dlg, bg=BG)
        librow.pack(fill='x', padx=z(14), pady=(z(8), z(2)))
        SW.Label(librow, text='U 盘库', bg=BG, fg=DIM, font=('Microsoft YaHei', 9)).pack(side='left')

        projrow = SW.Frame(dlg, bg=BG)
        projrow.pack(fill='x', padx=z(14), pady=(z(4), z(2)))
        SW.Label(projrow, text='项目', bg=BG, fg=DIM, font=('Microsoft YaHei', 9)).pack(side='left')

        body = SW.Frame(dlg, bg=BG)
        body.pack(fill='both', expand=True, padx=z(14), pady=(z(4), z(4)))

        canvas = tk.Canvas(body, bg=BG, highlightthickness=0, bd=0)
        sb = tk.Scrollbar(body, command=canvas.yview, width=z(12))
        canvas.config(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)
        inner = SW.Frame(canvas, bg=BG)
        win = canvas.create_window((0, 0), window=inner, anchor='nw')

        def on_conf(e=None):
            canvas.configure(scrollregion=canvas.bbox('all'))
        inner.bind('<Configure>', on_conf)
        canvas.bind('<Configure>', lambda e: canvas.itemconfigure(win, width=e.width))

        # 滚轮：Windows 上 Canvas 不响应滚轮，而且事件只发给「指针下的那个控件」。
        # 卡片是 Label/Frame 盖在 canvas 上，所以必须递归绑到每一个子控件，
        # 并 return 'break' 挡住主窗口的 bind_all 全局滚动。
        def _wheel(e):
            try:
                canvas.yview_scroll(int(-1 * (e.delta / 120)) * 3, 'units')
            except Exception:
                pass
            return 'break'

        def bind_wheel(w):
            try:
                w.bind('<MouseWheel>', _wheel)
                w.bind('<Button-4>', lambda e: (canvas.yview_scroll(-3, 'units'), 'break')[-1])
                w.bind('<Button-5>', lambda e: (canvas.yview_scroll(3, 'units'), 'break')[-1])
            except Exception:
                pass
            for c in w.winfo_children():
                bind_wheel(c)

        bar = SW.Frame(dlg, bg=BG)
        bar.pack(fill='x', padx=z(14), pady=(0, z(10)))

        def refresh():
            for w in inner.winfo_children():
                w.destroy()
            lib = state['lib']
            put_status('%d 条 · %d 个项目 · 只读' % (lib['items'], lib['projects']))
            rd = UsbLib(lib['root'])
            state['reader'] = rd
            projs = rd.projects()
            for w in projrow.winfo_children()[1:]:
                w.destroy()
            if not projs:
                SW.Label(inner, text='这个库里还没有素材。', bg=BG, fg=DIM,
                         font=('Microsoft YaHei', 10)).pack(anchor='w', padx=z(10), pady=z(20))
                return

            def pick(pname):
                state['proj'] = pname
                for c in projrow.winfo_children()[1:]:
                    try:
                        c.config(bg=ACCENT if c.cget('text').startswith(pname) else BTN)
                    except Exception:
                        pass
                show_items(pname)

            for pname, cnt, _dur, _act in projs:
                c = SW.Label(projrow, text='%s (%d)' % (pname, cnt), bg=BTN, fg=BTN_FG,
                             font=('Microsoft YaHei', 8), padx=8, pady=2, cursor='hand2')
                c.pack(side='left', padx=3)
                c.bind('<Button-1>', lambda e, p=pname: pick(p))
            pick(projs[0][0])
            bind_wheel(inner)

        def show_items(pname):
            for w in inner.winfo_children():
                w.destroy()
            rd = state['reader']
            rows = rd.items(pname)
            try:
                total_in_proj = rd.count(pname)
            except Exception:
                total_in_proj = len(rows)
            put_status('%s · 显示 %d / 共 %d 条' % (pname, len(rows), total_in_proj))
            if not rows:
                SW.Label(inner, text='这个项目是空的', bg=BG, fg=DIM,
                         font=('Microsoft YaHei', 9)).pack(anchor='w', padx=z(10), pady=z(16))
                return
            for i, (iid, path, name, tags, rating, dur) in enumerate(rows):
                card = SW.Frame(inner, bg=PANEL, highlightthickness=1, highlightbackground=LINE,
                                width=220, height=180)   # SW.Frame 会自己按 DPI 缩放，别再套 z()
                card.grid(row=i // 5, column=i % 5, padx=8, pady=8)
                card.grid_propagate(False)
                holder = SW.Label(card, text='…', bg='#05070a', fg=DIM,
                                  font=('Microsoft YaHei', 8))
                holder.place(x=4, y=4, width=210, height=118)
                SW.Label(card, text=name[:24], bg=PANEL, fg=FG, font=('Microsoft YaHei', 8),
                         anchor='w').place(x=6, y=124, width=150)
                _dt = ('%ds' % int(dur)) if (dur or 0) >= 1 else ('图片' if not dur else '')
                SW.Label(card, text=_dt, bg=PANEL, fg=DIM, font=('Microsoft YaHei', 7),
                         anchor='e').place(x=156, y=126, width=58)
                tstr = ' '.join('#' + t.strip() for t in (tags or '').replace('，', ',')
                                .split(',') if t.strip())[:30]
                SW.Label(card, text=tstr, bg=PANEL, fg=TAG_FG, font=('Microsoft YaHei', 7),
                         anchor='w').place(x=6, y=146, width=160)
                SW.Label(card, text=('★' * rating) if rating else '',
                         bg=PANEL, fg='#f2cc60', font=('Microsoft YaHei', 8),
                         anchor='e').place(x=160, y=146, width=44)
                # 缩略图：优先用 U 盘库自己的缓存，没有就用本机抽（只读素材）
                def _menu(ev, pp=path, nn=name, tg=tags, rt=rating):
                    m = tk.Menu(dlg, tearoff=0, bg=HEAD, fg=FG, activebackground=ACCENT,
                                activeforeground='white', bd=0)
                    m.add_command(label='拷这一条到本机',
                                  command=lambda: self._usb_copy_one(pp, nn, tg, rt, pname))
                    m.add_command(label='看大图', command=lambda: self._usb_preview(pp, nn))
                    try:
                        m.tk_popup(ev.x_root, ev.y_root)
                    finally:
                        m.grab_release()
                for _w in (card, holder):
                    _w.bind('<Double-Button-1>', lambda e, pp=path, nn=name:
                            self._usb_preview(pp, nn))
                    _w.bind('<Button-3>', _menu)
                if os.path.exists(path):
                    _hit = state.get('reader').thumb_hit(path) if state.get('reader') else None
                    if _hit:
                        self._usb_thumb(holder, _hit)
                    else:
                        self._thumb_pool(path, lambda t, h=holder: self._usb_thumb(h, t))
                else:
                    holder.config(text='%s 未连接' % drive_of(path))
            bind_wheel(inner)

        def copy_project():
            """把 U 盘库里当前项目的素材拷到本机库（保留标签/评分/分组）。"""
            pname = state.get('proj') or ''
            rd = state.get('reader')
            if not rd or not pname:
                return
            rows2 = rd.items(pname)
            if not rows2:
                return
            dest_root = media_root()
            dst_dir = os.path.join(dest_root, pname)
            if not messagebox.askyesno(
                    '拷到本机',
                    '把「%s」的 %d 条素材拷到本机库？\n\n目标：%s\n（已存在的会跳过，不动源文件）'
                    % (pname, len(rows2), dst_dir)):
                return
            done = {'n': 0}

            def work():
                n = 0
                for iid, path, name, tags, rating, dur in rows2:
                    if not os.path.exists(path):
                        continue
                    try:
                        os.makedirs(dst_dir, exist_ok=True)
                        d = os.path.join(dst_dir, name)
                        if not (os.path.exists(d) and os.path.getsize(d) == os.path.getsize(path)):
                            shutil.copy2(path, d)
                        n += 1
                    except Exception as e:
                        log('usb copy err %s' % e)
                return n

            def done_cb(n):
                done['n'] = n or 0
                # 拷完再按 U 盘库里的元数据入库（标签/评分照搬）
                added = 0
                for iid, path, name, tags, rating, dur in rows2:
                    d = os.path.join(dst_dir, name)
                    if not os.path.exists(d):
                        continue
                    if self.upsert(d, pname, '', tags, '', rating):
                        added += 1
                self._hint('拷到本机：文件 %d 个，入库 %d 条' % (done['n'], added))
                if self.page == 'items':
                    self.load_items()
                else:
                    self.render_projects()

            self.async_do(work, done_cb)

        def copy_root():
            try:
                dlg.clipboard_clear()
                dlg.clipboard_append(state['lib']['root'])
                put_status('已复制：%s' % state['lib']['root'])
            except Exception:
                pass

        def open_root():
            try:
                os.startfile(state['lib']['root'])
            except Exception as e:
                log('usb open err %s' % e)

        SW.Button(bar, text='拷这个项目到本机', command=copy_project, bg='#238636', fg='white',
                  relief='flat', font=('Microsoft YaHei', 9), padx=z(14), pady=z(5), bd=0,
                  cursor='hand2').pack(side='left', padx=(0, z(8)))
        SW.Button(bar, text='复制目录', command=copy_root, bg=BTN, fg=BTN_FG,
                  relief='flat', font=('Microsoft YaHei', 9), padx=z(14), pady=z(5), bd=0,
                  cursor='hand2').pack(side='left')
        SW.Button(bar, text='打开文件夹', command=open_root, bg=BTN, fg=BTN_FG,
                  relief='flat', font=('Microsoft YaHei', 9), padx=z(14), pady=z(5), bd=0,
                  cursor='hand2').pack(side='left', padx=z(8))
        SW.Button(bar, text='刷新', command=refresh, bg=BTN, fg=BTN_FG,
                  relief='flat', font=('Microsoft YaHei', 9), padx=z(14), pady=z(5), bd=0,
                  cursor='hand2').pack(side='left', padx=z(8))
        SW.Button(bar, text='关闭', command=dlg.destroy, bg=BTN, fg=BTN_FG,
                  relief='flat', font=('Microsoft YaHei', 9), padx=z(14), pady=z(5), bd=0,
                  cursor='hand2').pack(side='right')
        SW.Label(bar, text='只读：不会修改 U 盘上的库', bg=BG, fg=DIM,
                 font=('Microsoft YaHei', 8)).pack(side='right', padx=z(10))

        for info in libs:
            c = SW.Label(librow, text='%s %s' % (info['drive'], info['name']), bg=BTN,
                         fg=BTN_FG, font=('Microsoft YaHei', 8), padx=8, pady=2, cursor='hand2')
            c.pack(side='left', padx=3)

            def pick_lib(i=info, cc=c):
                state['lib'] = i
                for x in librow.winfo_children()[1:]:
                    try:
                        x.config(bg=BTN)
                    except Exception:
                        pass
                cc.config(bg=ACCENT)
                refresh()
            c.bind('<Button-1>', lambda e, f=pick_lib: f())
        try:
            librow.winfo_children()[1].config(bg=ACCENT)
        except Exception:
            pass
        refresh()

    def _grid_thumb(self, holder, t, w, h):
        try:
            if not t or not holder.winfo_exists():
                return
            if not str(t).lower().endswith('.png'):
                t = thumb_shown(t, z(w), z(h))
            if not t:
                return
            holder._ph = self._photo_cached(t)
            holder.config(image=holder._ph, text='')
        except Exception as e:
            log('grid thumb err %s' % e)
            try:
                holder.config(text='无缩略图')
            except Exception:
                pass

    def _grid_preview(self, t, name=''):
        try:
            dlg = SW.Toplevel(self.root)
            dlg.title('预览 · ' + (name or ''))
            sw_, sh_ = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            W, H = min(z(1100), sw_ - z(120)), min(z(760), sh_ - z(120))
            dlg.geometry('%dx%d+%d+%d' % (W, H, (sw_ - W) // 2, (sh_ - H) // 2))
            dlg.configure(bg='#05070a')
            if not t:
                SW.Label(dlg, text='没有可预览的缩略图（RAW 需要配对的 JPG）', bg='#05070a',
                         fg=DIM, font=('Microsoft YaHei', 11)).pack(expand=True)
            else:
                im = Image.open(t).convert('RGB')
                im.thumbnail((W - z(20), H - z(20)))
                ph = ImageTk.PhotoImage(im)
                lbl = SW.Label(dlg, image=ph, bg='#05070a', bd=0)
                lbl.image = ph
                lbl.pack(expand=True)
            dlg.bind('<Escape>', lambda e: dlg.destroy())
            dlg.bind('<space>', lambda e: dlg.destroy())
            self.popup(dlg)
        except Exception as e:
            log('grid preview err %s' % e)

    def _usb_copy_one(self, path, name, tags, rating, project):
        """把 U 盘库里的一条素材拷进本机库，标签/评分照搬。"""
        dest_root = media_root()
        dst_dir = os.path.join(dest_root, project or '未分类')
        dst = os.path.join(dst_dir, name)
        def work():
            os.makedirs(dst_dir, exist_ok=True)
            if os.path.exists(dst) and os.path.getsize(dst) == os.path.getsize(path):
                return True
            shutil.copy2(path, dst)
            return True

        def done(ok):
            if ok is False:
                return
            added = self.upsert(dst, project or '未分类', '', tags or '', '', int(rating or 0))
            self._hint(('已拷到本机：%s' % name) if added else '本机库里已有这条了')
            try:
                self.load_items()
            except Exception:
                pass

        def fail(e):
            log('usb copy one err %s' % e)
            messagebox.showerror('拷到本机', '复制失败：%s' % e)

        self._hint('正在拷到本机：%s …' % name)
        self.async_do(work, done, err=fail)

    def _usb_preview(self, path, name=''):
        """U 盘库里双击卡片：弹大图（只读，不动对方的库）。"""
        self.async_do(lambda p=path: thumb(p, wid=z(1400)),
                      lambda t: self._grid_preview(t, name))

    def _usb_thumb(self, holder, t):
        try:
            if not t or not holder.winfo_exists():
                return
            im = Image.open(t).convert('RGB')
            im.thumbnail((z(210), z(118)))
            holder._ph = ImageTk.PhotoImage(im)
            holder.config(image=holder._ph, text='')
        except Exception as e:
            log('usb thumb err %s' % e)
            try:
                holder.config(text='无缩略图')
            except Exception:
                pass

    def open_disk_health(self):
        """磁盘健康：能读到的 SMART 信息 + 对库内文件做读取扫描。"""
        dlg = SW.Toplevel(self.root)
        dlg.title('磁盘健康 / 读取扫描')
        sw_, sh_ = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = min(z(920), sw_ - z(120)), min(z(660), sh_ - z(120))
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw_ - W) // 2, (sh_ - H) // 2))
        dlg.configure(bg=BG)
        self.popup(dlg)

        SW.Label(dlg, text='磁盘健康', bg=BG, fg=FG, font=('Microsoft YaHei', 13, 'bold')).pack(
            anchor='w', padx=z(16), pady=(z(12), z(2)))
        SW.Label(dlg, text='SMART 只有 SSD / 机械硬盘提供；U 盘和存储卡通常读不到。下面的「读取扫描」'
                           '才是查坏块最实际的办法。',
                 bg=BG, fg=DIM, font=('Microsoft YaHei', 8), wraplength=z(820),
                 justify='left').pack(anchor='w', padx=z(16))

        # 体检周期
        cfg = SW.Frame(dlg, bg=BG)
        cfg.pack(fill='x', padx=z(16), pady=(z(8), 0))
        SW.Label(cfg, text='体检周期', bg=BG, fg=DIM, font=('Microsoft YaHei', 9)).pack(side='left')
        state = {'period': self.disk_period_days(), 'busy': False}
        warn_lbl = SW.Label(cfg, text='', bg=BG, fg='#f0b429', font=('Microsoft YaHei', 8))
        last_lbl = SW.Label(cfg, text='', bg=BG, fg=DIM, font=('Microsoft YaHei', 8))
        pchips = {}

        def refresh_last():
            last = self.disk_last_check()
            if last:
                days = int((time.time() - last) / 86400)
                last_lbl.config(text='上次检查：%s（%d 天前）' % (
                    time.strftime('%Y-%m-%d', time.localtime(last)), days))
            else:
                last_lbl.config(text='上次检查：从未')
            if state['period'] > DISK_PERIOD_WARN_DAYS:
                warn_lbl.config(text='⚠ 间隔超过 %d 天，坏块可能来不及发现' % DISK_PERIOD_WARN_DAYS)
            else:
                warn_lbl.config(text='')

        def pick_period(k, label):
            state['period'] = int(k)
            self.set_setting('disk_period', k)
            for kk, cc in pchips.items():
                on = (kk == k)
                cc.config(bg=ACCENT if on else BTN, fg='white' if on else BTN_FG)
            refresh_last()
            self.check_disk_reminder()

        for _k, _l in DISK_PERIODS:
            on = (str(state['period']) == _k)
            c = SW.Label(cfg, text=_l, bg=ACCENT if on else BTN,
                         fg='white' if on else BTN_FG, font=('Microsoft YaHei', 8),
                         padx=8, pady=2, cursor='hand2')
            c.pack(side='left', padx=(4, 0))
            c.bind('<Button-1>', lambda e, k=_k, l=_l: pick_period(k, l))
            pchips[_k] = c
        SW.Label(cfg, text='　', bg=BG).pack(side='left')
        warn_lbl.pack(side='left', padx=(6, 0))
        last_lbl.pack(side='right')
        refresh_last()

        body = SW.Frame(dlg, bg=PANEL)
        body.pack(fill='both', expand=True, padx=z(16), pady=z(10))
        txt = tk.Text(body, bg=BG, fg=BTN_FG, insertbackground=FG, relief='flat',
                      font=('Consolas', 9), wrap='word', padx=z(8), pady=z(8), height=10)
        sb = tk.Scrollbar(body, command=txt.yview, width=z(12))
        txt.config(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        txt.pack(side='left', fill='both', expand=True)

        def put(t):
            txt.insert('end', t + '\n')
            txt.see('end')

        def work_disks():
            out = run_ps(PS_DISKS, timeout=40)
            rel = run_ps(PS_RELIABILITY, timeout=40)
            return out, rel

        def done_disks(res):
            out, rel = res
            txt.delete('1.0', 'end')
            if not out:
                put('读取磁盘信息失败（PowerShell 不可用或被策略限制）。')
                return
            try:
                dpart, _, ppart = out.partition('@@PARTS@@')
                disks = json.loads(dpart) if dpart.strip() else []
                parts = json.loads(ppart) if ppart.strip() else []
            except Exception as e:
                put('解析磁盘信息失败：%s' % e)
                put(out[:800])
                return
            if isinstance(disks, dict):
                disks = [disks]
            if isinstance(parts, dict):
                parts = [parts]
            letters = {}
            for p in parts:
                dn = p.get('DiskNumber')
                dl = p.get('DriveLetter')
                if dl:
                    letters.setdefault(str(dn), []).append(str(dl) + ':')
            put('物理磁盘')
            for d in disks:
                dn = d.get('DeviceId')
                gb = round((d.get('Size') or 0) / 1073741824, 1)
                put('  磁盘 %s  %s  %s/%s  %s GB  状态 %s  盘符 %s' % (
                    dn, d.get('FriendlyName') or '—', d.get('MediaType') or '—',
                    d.get('BusType') or '—', gb, d.get('HealthStatus') or '—',
                    ' '.join(letters.get(str(dn), [])) or '（无盘符）'))
            put('')
            if '@@OK@@' in rel:
                try:
                    rr = json.loads(rel.split('@@OK@@')[0])
                    if isinstance(rr, dict):
                        rr = [rr]
                    put('可靠性计数')
                    for r in rr:
                        put('  磁盘 %s  温度 %s℃  通电 %s 小时  读错 %s  写错 %s  磨损 %s%%' % (
                            r.get('DeviceId'), r.get('Temperature') or '—', r.get('PowerOnHours') or '—',
                            r.get('ReadErrorsTotal') or 0, r.get('WriteErrorsTotal') or 0,
                            r.get('Wear') if r.get('Wear') is not None else '—'))
                except Exception as e:
                    put('可靠性计数解析失败：%s' % e)
            else:
                put('可靠性计数（温度/磨损/读写错误）：需要管理员权限，当前读不到。')
            put('')
            put('说明：真正的坏道「表面扫描」要管理员权限，并且整盘读一遍可能几小时，'
                '本程序不做。需要时用：chkdsk X: /r')
            put('这里的「读取扫描」只读库里已有的文件，能发现读不出来的坏块。')

        def do_read_scan():
            if state['busy']:
                return
            rows = [(p, nm) for p, nm in self.con.execute('SELECT path, name FROM items')]
            live = [r for r in rows if os.path.exists(r[0])]
            put('')
            put('开始读取扫描：%d 个文件（跳过缺失的 %d 个）…' % (len(live), len(rows) - len(live)))
            state['busy'] = True
            state['scan'] = {'done': 0, 'total': len(live), 't0': time.time()}
            set_progress(0, len(live))
            self._disk_tick(dlg, state, set_progress)

            def work():
                bad, slow, ok = [], [], 0
                for p, nm in live:
                    good, ms, err = read_probe(p)
                    state['scan']['done'] += 1
                    if not good:
                        bad.append((nm, err))
                    elif ms > 1500:
                        slow.append((nm, int(ms)))
                    else:
                        ok += 1
                return ok, bad, slow

            def done(r):
                state['busy'] = False
                sc = state.get('scan') or {}
                took = time.time() - sc.get('t0', time.time())
                set_progress(sc.get('total', 0), sc.get('total', 0),
                             '完成 · %d 个文件 / %.1f 秒' % (sc.get('total', 0), took))
                self.set_setting('disk_last_check', time.time())
                refresh_last()
                self.check_disk_reminder()
                ok, bad, slow = r
                put('读取正常 %d 个 · 读取失败 %d 个 · 明显偏慢 %d 个' % (ok, len(bad), len(slow)))
                for nm, err in bad[:15]:
                    put('  ✗ %s  —— %s' % (nm, err[:80]))
                for nm, ms in slow[:10]:
                    put('  ⚠ %s  —— %d ms' % (nm, ms))
                if not bad and not slow:
                    put('  没有发现读取问题。')
            self.async_do(work, done)

        prow = SW.Frame(dlg, bg=BG)
        prow.pack(fill='x', padx=z(16), pady=(0, z(6)))
        pcanvas = tk.Canvas(prow, height=z(10), bg=BG, highlightthickness=1,
                            highlightbackground=LINE, bd=0)
        pcanvas.pack(side='left', fill='x', expand=True)
        pfill = pcanvas.create_rectangle(0, 0, 0, z(10), fill='#238636', width=0)
        ptext = SW.Label(prow, text='', bg=BG, fg=DIM, font=('Microsoft YaHei', 8),
                         width=20, anchor='e')
        ptext.pack(side='right', padx=(8, 0))

        def set_progress(done, total, note=''):
            try:
                w = max(1, pcanvas.winfo_width())
                frac = 0 if not total else max(0.0, min(1.0, done / float(total)))
                pcanvas.coords(pfill, 0, 0, int(w * frac), z(10))
                if note:
                    ptext.config(text=note)
                else:
                    ptext.config(text='%d / %d · %d%%' % (done, total, int(frac * 100)))
            except Exception:
                pass

        bar = SW.Frame(dlg, bg=BG)
        bar.pack(fill='x', padx=z(16), pady=(0, z(12)))
        SW.Button(bar, text='读取扫描（库内文件）', command=do_read_scan, bg='#238636', fg='white',
                  relief='flat', font=('Microsoft YaHei', 9), padx=z(14), pady=z(5), bd=0,
                  cursor='hand2').pack(side='left')
        def mark_done():
            self.set_setting('disk_last_check', time.time())
            refresh_last()
            self.check_disk_reminder()
            put('')
            put('已记录：本次体检完成于 %s' % time.strftime('%Y-%m-%d %H:%M'))
        SW.Button(bar, text='标记今天已检查', command=mark_done, bg=BTN, fg=BTN_FG,
                  relief='flat', font=('Microsoft YaHei', 9), padx=z(14), pady=z(5), bd=0,
                  cursor='hand2').pack(side='left', padx=z(8))
        SW.Button(bar, text='重新读取磁盘信息', command=lambda: self.async_do(work_disks, done_disks),
                  bg=BTN, fg=BTN_FG, relief='flat', font=('Microsoft YaHei', 9),
                  padx=z(14), pady=z(5), bd=0, cursor='hand2').pack(side='left', padx=z(8))
        SW.Button(bar, text='关闭', command=dlg.destroy, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=z(14), pady=z(5), bd=0,
                  cursor='hand2').pack(side='right')

        txt.insert('end', '读取中…')
        self.async_do(work_disks, done_disks)

    def _disk_tick(self, dlg, state, set_progress):
        """扫描期间每 150ms 刷一次进度条；窗口关了或扫完就停。"""
        def tick():
            try:
                if not dlg.winfo_exists():
                    return
            except Exception:
                return
            sc = state.get('scan') or {}
            if sc.get('total'):
                set_progress(sc.get('done', 0), sc['total'])
            if state.get('busy'):
                dlg.after(150, tick)
        dlg.after(150, tick)

    def open_transfer(self):
        """素材库转移：把素材文件（可选连库）复制到新位置，校验后改库里的路径。"""
        rows = self.con.execute('SELECT id, path, name, size FROM items').fetchall()
        if not rows:
            messagebox.showinfo('素材库转移', '素材库还是空的。')
            return
        root_dir = os.path.normpath(media_root())
        inside = [r for r in rows if os.path.normpath(r[1]).lower().startswith(root_dir.lower() + os.sep)]
        outside = len(rows) - len(inside)
        total_bytes = sum((r[3] or 0) for r in inside)
        missing = sum(1 for r in inside if not os.path.exists(r[1]))

        dlg = SW.Toplevel(self.root)
        dlg.title('素材库转移')
        sw_, sh_ = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = min(z(880), sw_ - z(120)), min(z(640), sh_ - z(120))
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw_ - W) // 2, (sh_ - H) // 2))
        dlg.configure(bg=BG)
        self.popup(dlg)

        SW.Label(dlg, text='素材库转移', bg=BG, fg=FG, font=('Microsoft YaHei', 13, 'bold')).pack(
            anchor='w', padx=z(16), pady=(z(12), z(2)))
        SW.Label(dlg, text='把素材文件复制到新盘，校验大小后再改库里的路径。原文件默认保留，确认无误自己删。',
                 bg=BG, fg=DIM, font=('Microsoft YaHei', 8), wraplength=z(780),
                 justify='left').pack(anchor='w', padx=z(16))

        info = SW.Frame(dlg, bg=BG)
        info.pack(fill='x', padx=z(16), pady=(z(8), 0))
        SW.Label(info, text='当前素材根目录：%s' % root_dir, bg=BG, fg=BTN_FG,
                 font=('Microsoft YaHei', 9), anchor='w').pack(fill='x')
        SW.Label(info, text='库内 %d 条，其中 %d 条在这个根目录下（记录共 %.1f GB，含缺失/盘符已换的）；'
                            '缺失 %d 条；另有 %d 条在别的盘，本次不处理。'
                 % (len(rows), len(inside), total_bytes / 1073741824.0, missing, outside),
                 bg=BG, fg=DIM, font=('Microsoft YaHei', 8), anchor='w',
                 wraplength=z(780), justify='left').pack(fill='x', pady=(z(2), 0))

        dstrow = SW.Frame(dlg, bg=BG)
        dstrow.pack(fill='x', padx=z(16), pady=(z(10), 0))
        SW.Label(dstrow, text='目标文件夹', bg=BG, fg=DIM, font=('Microsoft YaHei', 9),
                 width=8, anchor='w').pack(side='left')
        dst_var = tk.StringVar(value='')
        SW.Entry(dstrow, textvariable=dst_var, bg=HEAD, fg=FG, insertbackground=FG,
                 relief='flat', highlightthickness=1, highlightbackground=LINE,
                 font=('Microsoft YaHei', 10)).pack(side='left', fill='x', expand=True, ipady=4)

        def pick_dst():
            d0 = filedialog.askdirectory(title='选择新的素材存放目录（例如 E:\素材）')
            if d0:
                dst_var.set(os.path.normpath(d0))
        SW.Button(dstrow, text='选择…', command=pick_dst, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=z(10), pady=z(2), bd=0,
                  cursor='hand2').pack(side='left', padx=(z(8), 0))

        opt = SW.Frame(dlg, bg=BG)
        opt.pack(fill='x', padx=z(16), pady=(z(8), 0))
        v_cache = tk.BooleanVar(value=True)
        v_db = tk.BooleanVar(value=False)
        v_del = tk.BooleanVar(value=False)
        for var, text in ((v_cache, '同时复制缩略图与时间轴缓存'),
                          (v_db, '同时把库文件 media.db 复制到 <目标>\\data（U 盘/新机器用）'),
                          (v_del, '复制并校验通过后删除源文件（谨慎）')):
            SW.Checkbutton(opt, text=text, variable=var, bg=BG, fg=BTN_FG, selectcolor='#1f6feb',
                           activebackground=BG, activeforeground='white', font=('Microsoft YaHei', 9),
                           bd=0, highlightthickness=0).pack(anchor='w')

        prow = SW.Frame(dlg, bg=BG)
        prow.pack(fill='x', padx=z(16), pady=(z(8), z(4)))
        pcanvas = tk.Canvas(prow, height=z(10), bg=BG, highlightthickness=1,
                            highlightbackground=LINE, bd=0)
        pcanvas.pack(side='left', fill='x', expand=True)
        pfill = pcanvas.create_rectangle(0, 0, 0, z(10), fill='#238636', width=0)
        ptext = SW.Label(prow, text='', bg=BG, fg=DIM, font=('Microsoft YaHei', 8),
                         width=24, anchor='e')
        ptext.pack(side='right', padx=(z(8), 0))

        log_box = tk.Text(dlg, height=9, bg=BG, fg=BTN_FG, relief='flat',
                          font=('Microsoft YaHei', 9), wrap='word', padx=z(8), pady=z(6))
        log_box.pack(fill='both', expand=True, padx=z(16), pady=(z(2), z(6)))

        def put(t):
            log_box.insert('end', t + '\n')
            log_box.see('end')

        bar = SW.Frame(dlg, bg=BG)
        bar.pack(fill='x', padx=z(16), pady=(0, z(12)))
        state = {'busy': False}

        def set_progress(done, total, note=''):
            try:
                w = max(1, pcanvas.winfo_width())
                frac = 0 if not total else max(0.0, min(1.0, done / float(total)))
                pcanvas.coords(pfill, 0, 0, int(w * frac), z(10))
                ptext.config(text=note or ('%d / %d · %d%%' % (done, total, int(frac * 100))))
            except Exception:
                pass

        def start():
            if state['busy']:
                return
            dst_root = os.path.normpath(dst_var.get().strip() or '')
            if not dst_root or not os.path.isdir(dst_root):
                messagebox.showwarning('素材库转移', '先选一个存在的目标文件夹。')
                return
            if dst_root.lower() == root_dir.lower():
                messagebox.showwarning('素材库转移', '目标就是当前根目录，不用搬。')
                return
            if dst_root.lower().startswith(root_dir.lower() + os.sep):
                messagebox.showwarning('素材库转移', '目标不能放在当前素材根目录里面。')
                return
            plan = self.transfer_plan(dst_root, root_dir)
            jobs, need = plan['jobs'], plan['need']
            if plan.get('skipped_vol'):
                put('跳过 %d 个「盘符已换」的文件（不是原来那张盘，内容可能对不上）'
                    % len(plan['skipped_vol']))
            if not jobs:
                if plan.get('skipped_vol'):
                    messagebox.showwarning(
                        '素材库转移',
                        '待转移的文件全部被判为「盘符已换」：\n'
                        '盘符还是那个，但现在插的不是原来那张盘，复制过去内容会对不上。\n\n'
                        '请插回原盘，或先用「修复路径」把记录指到真实文件上。')
                else:
                    messagebox.showinfo('素材库转移', '这个根目录下没有可复制的文件（可能都在别的盘）。')
                return
            # 空间预检：先算总量，不够就别开拷（拷到一半失败最伤）
            ok_space, free = transfer_space_ok(dst_root, need)
            if not ok_space:
                messagebox.showwarning(
                    '素材库转移',
                    '目标盘空间不够：\n需要 %.1f GB，可用 %.1f GB。\n\n换个位置或先清理一下。'
                    % (need / 1073741824.0, free / 1073741824.0))
                return
            put('计划复制 %d 个文件，共 %.1f GB；目标可用 %.1f GB'
                % (len(jobs), need / 1073741824.0, free / 1073741824.0))
            state['busy'] = True
            state['job'] = {'done': 0, 'total': len(jobs), 'cur': ''}
            set_progress(0, len(jobs))

            def work():
                return self.transfer_copy(jobs, lambda d, t, c: state['job'].update(done=d, total=t, cur=c))

            def poll():
                try:
                    if not dlg.winfo_exists():
                        return
                except Exception:
                    return
                if state['busy']:
                    j = state.get('job') or {}
                    set_progress(j.get('done', 0), j.get('total', 1),
                                 '%d / %d · %s' % (j.get('done', 0), j.get('total', 1),
                                                   (j.get('cur') or '')[:18]))
                    dlg.after(200, poll)
            dlg.after(200, poll)

            def done(res):
                state['busy'] = False
                ok, bad = res
                set_progress(len(ok) + len(bad), len(ok) + len(bad),
                             '复制完成 · 成功 %d / 失败 %d' % (len(ok), len(bad)))
                for src, err in bad[:15]:
                    put('  ✗ %s —— %s' % (os.path.basename(src), err[:70]))
                if not ok:
                    put('没有成功的文件：库没改，也没有删任何源文件。')
                    return
                # 备份 → 改库 → 最后才删源（顺序反了会出现「文件没了、库还指旧路径」）
                n, bk, gone, failed = self.transfer_commit(ok, v_del.get())
                put('已改库 %d 条，备份：%s' % (n, os.path.basename(bk)))
                if v_del.get():
                    put('已删除源文件 %d 个%s'
                        % (gone, ('，%d 个删除失败（可手动删）' % failed) if failed else ''))
                # 可选：连缓存 / 库文件一起搬
                try:
                    if v_cache.get():
                        for sub_name, src_dir in (('thumbs', TH), ('strips', STRIP)):
                            if os.path.isdir(src_dir):
                                shutil.copytree(src_dir, os.path.join(dst_root, 'data', sub_name),
                                                dirs_exist_ok=True)
                        put('已复制缩略图/时间轴缓存到 <目标>\\data')
                    if v_db.get():
                        os.makedirs(os.path.join(dst_root, 'data'), exist_ok=True)
                        self.con.commit()
                        tgt_db = os.path.join(dst_root, 'data', 'media.db')
                        if os.path.exists(tgt_db):
                            # 目标已经有库：先备份，绝不直接覆盖
                            bak = tgt_db + '.bak-' + time.strftime('%Y%m%d-%H%M%S')
                            shutil.copy2(tgt_db, bak)
                            put('目标已有 media.db，已备份到 %s' % os.path.basename(bak))
                        shutil.copy2(DB, tgt_db)
                        put('已复制 media.db 到 <目标>\\data（便携版可带 portable.txt 直接用）')
                except Exception as e:
                    put('复制缓存/库文件失败：%s' % e)
                put('')
                put('完成。建议先在新的根目录里抽查几个文件，确认无误后再删除旧素材。')
                self.load_items() if self.page == 'items' else self.render_projects()
                log('transfer: %d ok, %d bad -> %s' % (len(ok), len(bad), dst_root))

            self.async_do(work, done)

        SW.Button(bar, text='开始转移', command=start, bg='#238636', fg='white', relief='flat',
                  font=('Microsoft YaHei', 10), padx=z(18), pady=z(6), bd=0,
                  cursor='hand2').pack(side='right')
        SW.Button(bar, text='关闭', command=dlg.destroy, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=z(16), pady=z(6), bd=0,
                  cursor='hand2').pack(side='right', padx=z(8))

    def transfer_plan(self, dst_root, root_dir=None):
        """素材库转移计划（纯读，不写库、不做文件 IO 以外的副作用）。

        root_dir 缺省取 media_root()。返回 dict：
        rows/inside/outside/missing 为条数，db_bytes 为库记录总字节，
        jobs=[(id, 源, 目标, 实际字节)]，need 为实际需复制的字节。
        """
        _VOL_CACHE.clear()          # 转移前强制重读卷号：刚换过盘时缓存可能是旧的
        rows = self.con.execute('SELECT id, path, name, size FROM items').fetchall()
        root = os.path.normpath(root_dir or media_root())
        inside = [r for r in rows if os.path.normpath(r[1]).lower().startswith(root.lower() + os.sep)]
        outside = len(rows) - len(inside)
        db_bytes = sum((r[3] or 0) for r in inside)
        missing = sum(1 for r in inside if not os.path.exists(r[1]))
        jobs = []
        need = 0
        skipped_vol = []
        vols = {r[0]: (r[1] or '') for r in self.con.execute('SELECT id, vol FROM items')}
        for iid, path, name, size in inside:
            src = os.path.normpath(path)
            if not os.path.exists(src):
                continue
            if vol_state(src, vols.get(iid, '')) == 'mismatch':
                skipped_vol.append(src)
                continue
            try:
                real_sz = os.path.getsize(src)
            except Exception:
                continue
            rel = os.path.relpath(src, root)
            jobs.append((iid, src, os.path.join(os.path.normpath(dst_root), rel), real_sz))
            need += real_sz
        return {'rows': len(rows), 'inside': len(inside), 'outside': outside,
                'db_bytes': db_bytes, 'missing': missing, 'jobs': jobs, 'need': need,
                'skipped_vol': skipped_vol}

    def transfer_copy(self, jobs, prog=None):
        """逐文件复制 + 校验字节数。prog(done, total, cur) 供进度回显。
        返回 (ok, bad)：ok=[(id, 源, 目标)]，bad=[(源, 原因)]。不写库、不删源。"""
        ok, bad = [], []
        total = len(jobs)
        for idx, (iid, src, dst, sz) in enumerate(jobs):
            if prog:
                prog(idx, total, os.path.basename(src))
            try:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
                good, why = verify_copy(src, dst, sz)
                if good:
                    ok.append((iid, src, dst))
                    if why:
                        log('transfer warn: %s %s' % (src, why))
                else:
                    bad.append((src, why))
            except Exception as e:
                bad.append((src, str(e)))
        if prog:
            prog(total, total, '')
        return ok, bad

    def transfer_commit(self, ok, delete_source):
        """备份库 → 改库 → （可选）删源。返回 (改库条数, 备份路径, 删源数, 删失败数)。
        只改 ok 里的记录；改库成功之后才删源，顺序不能反。"""
        if not ok:
            return 0, '', 0, 0
        bdir = os.path.join(APP_DIR, 'backup')
        os.makedirs(bdir, exist_ok=True)
        bk = os.path.join(bdir, 'media-%s.db' % time.strftime('%Y%m%d-%H%M%S'))
        self.con.commit()
        try:
            shutil.copy2(DB, bk)
        except Exception as e:
            log('transfer backup failed: %s' % e)
            try:
                messagebox.showerror('素材库转移',
                                     '备份数据库失败，已中止，未做任何改动。\n\n%s' % e)
            except Exception:
                pass
            return 0, '', 0, 0
        n = 0
        _vcache = {}
        moved_ids = set()           # 只有这些 id 的源文件才允许删
        for iid, src, dst in ok:
            try:
                dst = os.path.abspath(dst)
                d_ = drive_of(dst)
                if d_ not in _vcache:
                    _vcache[d_] = volume_serial(dst)      # 搬到新盘后卷序列号必须跟着变
                self.con.execute('UPDATE items SET path=?, name=?, vol=? WHERE id=?',
                                 (dst, os.path.basename(dst), _vcache[d_], iid))
                n += 1
                moved_ids.add(iid)
            except Exception as e:
                log('transfer update err %s' % e)
        self.con.commit()
        skipped = len(ok) - len(moved_ids)
        if skipped:
            log('transfer skipped %d rows (update failed)' % skipped)
            try:
                messagebox.showwarning(
                    '素材库转移',
                    '有 %d 条记录改库失败（目标路径可能已被别的记录占用），\n'
                    '这些记录的源文件不会被删除。' % skipped)
            except Exception:
                pass
        gone = failed = 0
        if delete_source:
            for iid, src, dst in ok:
                if iid not in moved_ids:
                    continue        # 库没改成功，绝不删源
                try:
                    os.remove(src)
                    gone += 1
                except Exception as e:
                    failed += 1
                    log('transfer del err %s' % e)
        log('transfer committed %d rows, backup=%s, deleted=%d' % (n, bk, gone))
        if n > 0:
            try:
                self.set_setting('guide_card_done', 1)
                self._bump = getattr(self, '_bump', 0) + 1
            except Exception:
                pass
        return n, bk, gone, failed

    def clear_audio_cache(self):
        """删掉 data\\audio 下抽出来的 WAV（只删缓存，不动素材）。"""
        try:
            n = len(os.listdir(AUDIO_DIR))
        except Exception:
            n = 0
        if not n:
            messagebox.showinfo('音频缓存', '还没有音频缓存。')
            return
        size = 0
        for fn in os.listdir(AUDIO_DIR):
            try:
                size += os.path.getsize(os.path.join(AUDIO_DIR, fn))
            except Exception:
                pass
        if not messagebox.askyesno('音频缓存', '有 %d 个缓存文件，共 %.1f MB。\n删除后下次预览会重新抽取。继续？'
                                   % (n, size / 1048576.0)):
            return
        self.audio.close()
        ok = 0
        for fn in os.listdir(AUDIO_DIR):
            try:
                os.remove(os.path.join(AUDIO_DIR, fn))
                ok += 1
            except Exception:
                pass
        messagebox.showinfo('音频缓存', '已删除 %d 个文件。' % ok)

    def export_list(self):
        """把当前项目（或全库）的素材导出成 CSV 清单，交付/对账用。"""
        proj = self.project if self.page in ('items', 'detail') and self.project else ''
        where, args = ('', ()) if not proj else (" WHERE COALESCE(project,'未分类')=?", (proj,))
        rows = self.con.execute(
            'SELECT project, name, grp, tags, COALESCE(rating,0), dur, res, fps, size, path, added'
            ' FROM items' + where + ' ORDER BY project, grp, name', args).fetchall()
        if not rows:
            messagebox.showinfo('导出清单', '没有可导出的素材。')
            return
        rdir = os.path.join(APP_DIR, 'reports')
        os.makedirs(rdir, exist_ok=True)
        tag = ('_' + re.sub(r'[\\/:*?"<>|]', '_', proj)) if proj else '_全部'
        fp = os.path.join(rdir, 'list%s_%s.csv' % (tag, time.strftime('%Y%m%d-%H%M%S')))
        try:
            import csv
            with open(fp, 'w', encoding='utf-8-sig', newline='') as fh:
                w = csv.writer(fh)
                w.writerow(['项目', '文件名', '分组', '标签', '评分', '时长秒', '分辨率',
                            '帧率', '大小MB', '路径', '添加时间'])
                for (pj, nm, grp, tags, rating, dur, res, fps, size, path, added) in rows:
                    w.writerow([pj or '未分类', nm, grp or '', tags or '', rating,
                                dur or 0, res or '', fps or '',
                                round((size or 0) / 1048576, 1), path,
                                time.strftime('%Y-%m-%d %H:%M', time.localtime(added or 0))])
        except Exception as e:
            log('export_list err %s' % e)
            messagebox.showerror('导出清单', '写文件失败：%s' % e)
            return
        log('export_list: %d rows -> %s' % (len(rows), fp))
        if messagebox.askyesno('导出清单', '已导出 %d 条到：\n%s\n\n现在打开文件夹？' % (len(rows), fp)):
            try:
                os.startfile(os.path.dirname(fp))
            except Exception:
                pass

    def backfill_vol(self):
        """给现有记录补记卷序列号（只补「文件此刻存在」的）。"""
        rows = self.con.execute("SELECT id, path FROM items WHERE COALESCE(vol,'')=''").fetchall()
        if not rows:
            messagebox.showinfo('卷序列号', '所有记录都已经有卷序列号了。')
            return
        if not messagebox.askyesno(
                '卷序列号',
                '有 %d 条记录没有卷序列号。\n\n会按「这些文件此刻所在的盘」记录；\n'
                '只有确定现在插的就是原来那张盘，才该补。\n\n继续？' % len(rows)):
            return
        try:
            bdir = os.path.join(APP_DIR, 'backup')
            os.makedirs(bdir, exist_ok=True)
            self.con.commit()
            shutil.copy2(DB, os.path.join(bdir, 'media-%s.db' % time.strftime('%Y%m%d-%H%M%S')))
        except Exception as e:
            log('backfill backup err %s' % e)
        n, skip = 0, 0
        for iid, path in rows:
            if not os.path.exists(path):
                skip += 1
                continue
            v = volume_serial(path)
            if not v:
                skip += 1
                continue
            self.con.execute('UPDATE items SET vol=? WHERE id=?', (v, iid))
            n += 1
        self.con.commit()
        log('backfill vol: %d ok, %d skipped' % (n, skip))
        try:
            self.vol_chip.pack_forget()
        except Exception:
            pass
        messagebox.showinfo('卷序列号', '已补记 %d 条；%d 条跳过（文件不在或读不到卷）。' % (n, skip))
        if self.page == 'projects':
            self.render_projects()
        elif self.page == 'items':
            self.load_items()

    def open_repair(self):
        rows = self.con.execute('SELECT id, path, name, project, size, dur FROM items').fetchall()
        if not rows:
            messagebox.showinfo('修复路径', '素材库还是空的。')
            return
        allg = {}
        for r in rows:
            allg.setdefault(drive_of(r[1]) or '(无盘符)', []).append(r)
        miss_n = {d: sum(1 for r in items if not os.path.exists(r[1])) for d, items in allg.items()}
        sel = {'drives': {d for d, n in miss_n.items() if n}}
        groups = {}

        dlg = SW.Toplevel(self.root)
        dlg.title('修复失效路径')
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = min(z(900), sw - z(120)), min(z(640), sh - z(120))
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw - W) // 2, (sh - H) // 2))
        dlg.configure(bg=BG)
        self.popup(dlg)

        SW.Label(dlg, text='修复失效路径', bg=BG, fg=FG, font=('Microsoft YaHei', 13, 'bold')).pack(
            anchor='w', padx=18, pady=(14, 2))
        SW.Label(dlg, text='库内 %d 条记录，其中 %d 条找不到文件。搬家（如 D: → E:）也可以：先在上面点选源盘。'
                          % (len(rows), sum(miss_n.values())),
                 bg=BG, fg=BTN_FG, font=('Microsoft YaHei', 9)).pack(anchor='w', padx=18, pady=(0, 6))

        # 源盘选择：默认选中「有失效文件」的盘；也可以手动点选别的盘做整体搬家
        srcrow = SW.Frame(dlg, bg=BG)
        srcrow.pack(fill='x', padx=18, pady=(0, 6))
        SW.Label(srcrow, text='源盘', bg=BG, fg=DIM, font=('Microsoft YaHei', 9)).pack(side='left', padx=(0, 6))
        chips = {}

        def refresh_chips():
            for d, c in chips.items():
                on = d in sel['drives']
                c.config(bg=ACCENT if on else BTN, fg='white' if on else BTN_FG)

        def toggle_drive(d):
            if d in sel['drives']:
                sel['drives'].discard(d)
            else:
                sel['drives'].add(d)
            refresh_chips()
            render_targets()

        for dname in sorted(allg, key=lambda x: (x == '(无盘符)', x)):
            n = len(allg[dname])
            m = miss_n.get(dname, 0)
            c = SW.Label(srcrow, text='%s %d 条%s' % (dname, n, ('  失效 %d' % m) if m else ''),
                         bg=BTN, fg=BTN_FG, font=('Microsoft YaHei', 8),
                         padx=8, pady=2, cursor='hand2')
            c.pack(side='left', padx=3)
            c.bind('<Button-1>', lambda e, d=dname: toggle_drive(d))
            chips[dname] = c
        refresh_chips()

        body = SW.Frame(dlg, bg=BG)
        body.pack(fill='x', padx=18)
        drives = sorted(existing_drives(force=True))
        targets = {}

        def render_targets():
            for w in body.winfo_children():
                w.destroy()
            targets.clear()
            groups.clear()
            if not sel['drives']:
                SW.Label(body, text='先点上面的源盘按钮，再给每个源盘指定目标位置。',
                         bg=BG, fg=DIM, font=('Microsoft YaHei', 9)).pack(anchor='w', pady=10)
                return
            for dname in sorted(sel['drives'], key=lambda x: (x == '(无盘符)', x)):
                items = allg[dname]
                groups[dname] = items
                box = SW.Frame(body, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
                box.pack(fill='x', pady=4)
                SW.Label(box, text=dname if dname.endswith(':') else dname, bg=PANEL, fg='#f0b429',
                         font=('Microsoft YaHei', 11, 'bold'), width=6, anchor='w').pack(side='left', padx=(10, 2), pady=10)
                SW.Label(box, text='%d 条' % len(items), bg=PANEL, fg=FG, font=('Microsoft YaHei', 9)).pack(
                    side='left', padx=(0, 10))
                SW.Label(box, text=items[0][1][:58] + '…', bg=PANEL, fg=DIM,
                         font=('Microsoft YaHei', 8), anchor='w').pack(side='left', fill='x', expand=True)

                targets[dname] = ''
                tbtn = SW.Button(box, text='选择目标…', relief='flat', bg=BTN, fg=BTN_FG,
                                 font=('Microsoft YaHei', 9), padx=10, pady=2, bd=0, cursor='hand2')

                def set_target(val, _d=dname, _b=tbtn):
                    targets[_d] = val
                    _b.config(text=('→ ' + val) if len(val) == 2 else ('文件夹：' + os.path.basename(val.rstrip('\\'))),
                              fg=ACCENT)

                def pick_folder(_d=dname):
                    d0 = filedialog.askdirectory(title='选择该组素材现在所在的目录')
                    if d0:
                        set_target(d0)

                def choose_menu(_b=tbtn):
                    menu = SW.Menu(dlg, tearoff=0, bg=HEAD, fg=FG, activebackground=ACCENT,
                                   activeforeground='white', bd=0)
                    for dd in drives:
                        menu.add_command(label='把 %s 改写到  %s' % (dname, dd),
                                         command=lambda v=dd: set_target(v))
                    menu.add_separator()
                    menu.add_command(label='选择文件夹（按文件名搜索）…', command=pick_folder)
                    try:
                        menu.tk_popup(_b.winfo_rootx(), _b.winfo_rooty() + _b.winfo_height())
                    finally:
                        menu.grab_release()

                tbtn.config(command=choose_menu)
                tbtn.pack(side='right', padx=(0, 8), pady=10)
                SW.Label(box, text='目标', bg=PANEL, fg=DIM, font=('Microsoft YaHei', 8)).pack(side='right', padx=(0, 6))
                if len(drives) == 1:
                    set_target(drives[0])
        render_targets()

        SW.Label(dlg, text='写入前会自动备份 media.db 到 data\\backup\\；只改写「目标位置确实存在」的记录，'
                           '其余保持原样并计入报告。', bg=BG, fg=DIM,
                 font=('Microsoft YaHei', 8), anchor='w').pack(fill='x', padx=18, pady=(6, 2))

        txt = SW.Text(dlg, height=8, bg=BG, fg=BTN_FG, relief='flat', font=('Microsoft YaHei', 9))
        txt.pack(fill='both', expand=True, padx=18, pady=(4, 4))

        state = {'plans': None, 'busy': False}
        btns = {}

        def put(msg):
            txt.insert('end', msg + '\n')
            txt.see('end')

        def build_plans():
            return self.repair_plan(groups, targets)

        def do_scan():
            if state['busy']:
                return
            state['busy'] = True
            txt.delete('1.0', 'end')
            put('开始扫描目标位置…')

            def work():
                return build_plans()

            def done(plans):
                state['busy'] = False
                state['plans'] = plans
                ok = [p for p in plans if p[3]]
                why = {}
                for p in plans:
                    if not p[3]:
                        r = p[4] if len(p) > 4 else 'missing'
                        why[r] = why.get(r, 0) + 1
                put('可改写 %d 条；跳过 %d 条（未找到 %d / 尺寸不符 %d / 时长不符 %d）'
                    % (len(ok), len(plans) - len(ok), why.get('missing', 0),
                       why.get('size', 0), why.get('dur', 0)))
                tipmap = {'missing': '（未找到）', 'size': '（尺寸不符，未改写）',
                          'dur': '（时长不符，未改写）', 'unverified': '（无法校验，需人工确认）'}
                for p in plans[:12]:
                    iid, old, new, good = p[0], p[1], p[2], p[3]
                    reason = p[4] if len(p) > 4 else ''
                    if good:
                        put('  ✓ ' + os.path.basename(old) + '  →  ' + new)
                    else:
                        put(('  ⚠ ' if reason in ('size', 'dur', 'unverified') else '  ✗ ')
                            + os.path.basename(old) + '  ' + tipmap.get(reason, '（未找到）'))
                if len(plans) > 12:
                    put('  …共 %d 条' % len(plans))
                if ok:
                    btns['apply'].config(state='normal', bg='#238636',
                                         text='开始修复 %d 条' % len(ok))
                else:
                    put('没有找到可改写的位置：确认目标盘/文件夹选对了。')
            self.async_do(work, done)

        def do_apply():
            plans = state['plans']
            if not plans:
                messagebox.showinfo('修复路径', '请先点「预览」扫描一遍。')
                return
            ok = [p for p in plans if p[3]]
            if not ok:
                messagebox.showinfo('修复路径', '没有找到可改写的位置。')
                return
            if not messagebox.askyesno('修复路径', '将改写 %d 条记录的路径，先备份数据库。继续？' % len(ok)):
                return
            try:
                n, bk = self.repair_apply(plans)
            except Exception as e:
                messagebox.showerror('修复路径', '写入失败，已中止：%s' % e)
                return
            put('已备份 → ' + bk)
            put('已改写 %d 条' % n)
            dlg.after(500, lambda: (dlg.destroy(), self.show_projects()))

        bar = SW.Frame(dlg, bg=BG)
        bar.pack(fill='x', padx=18, pady=(0, 12))
        SW.Button(bar, text='预览（不写入）', command=do_scan, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=14, pady=5, bd=0, cursor='hand2').pack(side='right', padx=6)
        btns['apply'] = SW.Button(bar, text='开始修复', command=do_apply, bg='#2b3b2f', fg='white',
                                  relief='flat', font=('Microsoft YaHei', 9), padx=14, pady=5, bd=0,
                                  cursor='hand2', state='disabled', disabledforeground='#8b949e')
        btns['apply'].pack(side='right', padx=6)
        SW.Button(bar, text='关闭', command=dlg.destroy, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=14, pady=5, bd=0, cursor='hand2').pack(side='left')

    def repair_plan(self, groups, targets):
        """groups: {盘符: [(id, path, name, project[, size, dur]), ...]}，targets: {盘符: 目标盘或目录}。

        返回 [(id, 旧路径, 新路径, 是否可安全改写, 原因)]；纯读，不写库。
        只有「存在 + 尺寸一致 + 时长一致」才算可改写；同名但尺寸/时长对不上的，
        标成 size/dur 让人工确认，避免把标签打到别的片子上。
        """
        def verify(np, size, dur):
            """尺寸优先：字节数完全一致就直接认（同名同尺寸几乎不可能是别的片子）；
            库里没有尺寸记录时才退化成时长比对。"""
            if not np or not os.path.exists(np):
                return False, 'missing'
            try:
                if size:
                    if os.path.getsize(np) != int(size):
                        return False, 'size'
                    return True, ''
            except Exception:
                pass
            has_dur = bool(dur) and float(dur) > 1
            if has_dur:
                try:
                    real = probe(np)[0] or 0
                except Exception:
                    real = 0
                if real and abs(real - float(dur)) > 0.5:
                    return False, 'dur'
            if not size and not has_dur:
                return False, 'unverified'     # 两条校验依据都没有，不自动改写
            return True, ''

        plans = []
        for dname, items in groups.items():
            tgt = (targets.get(dname) or '').strip()
            if not tgt:
                continue
            if len(tgt) == 2 and tgt[1] == ':':
                for it in items:
                    iid, path, name, proj = it[0], it[1], it[2], it[3]
                    size = it[4] if len(it) > 4 else 0
                    dur = it[5] if len(it) > 5 else 0
                    np = os.path.abspath(tgt + path[2:])
                    ok, why = verify(np, size, dur)
                    plans.append((iid, path, np, ok, why))
            else:
                index = {}
                for base, _, fs in os.walk(tgt):
                    for fn in fs:
                        index.setdefault(fn.lower(), []).append(os.path.join(base, fn))
                for it in items:
                    iid, path, name, proj = it[0], it[1], it[2], it[3]
                    size = it[4] if len(it) > 4 else 0
                    dur = it[5] if len(it) > 5 else 0
                    cands = index.get(os.path.basename(path).lower()) or []
                    np, ok, why = '', False, 'missing'
                    # 同名可能有多个，优先选尺寸一致的
                    best = None
                    for c in cands:
                        good, reason = verify(c, size, dur)
                        if good:
                            best = (c, True, '')
                            break
                        if best is None:
                            best = (c, False, reason)
                    if best:
                        np, ok, why = os.path.abspath(best[0]), best[1], best[2]
                    plans.append((iid, path, np, ok, why))
        return plans

    def repair_apply(self, plans):
        """先备份库，再只改写「校验通过」的记录。返回 (写入条数, 备份路径)。"""
        ok = [p for p in plans if len(p) > 3 and p[3]]
        if not ok:
            return 0, ''
        bdir = os.path.join(APP_DIR, 'backup')
        os.makedirs(bdir, exist_ok=True)
        bk = os.path.join(bdir, 'media-%s.db' % time.strftime('%Y%m%d-%H%M%S'))
        self.con.commit()
        try:
            shutil.copy2(DB, bk)
        except Exception as e:
            log('repair backup failed: %s' % e)
            try:
                messagebox.showerror('修复路径',
                                     '备份数据库失败，已中止，未做任何改动。\n\n%s' % e)
            except Exception:
                pass
            return 0, ''
        n = 0
        _vcache = {}
        skipped = 0
        for p in ok:
            iid, old, new = p[0], p[1], p[2]
            try:
                new = os.path.abspath(new)      # 统一成和 upsert 一样的键，否则会重复入库
                d_ = drive_of(new)
                if d_ not in _vcache:
                    _vcache[d_] = volume_serial(new)
                self.con.execute('UPDATE items SET path=?, name=?, vol=? WHERE id=?',
                                 (new, os.path.basename(new), _vcache[d_], iid))
                n += 1
            except Exception as e:
                skipped += 1
                log('repair err %s' % e)
        self.con.commit()
        log('repair applied %d rows, skipped %d, backup=%s' % (n, skipped, bk))
        if skipped:
            try:
                messagebox.showwarning('修复路径',
                                       '有 %d 条记录改写失败（目标路径可能已被别的记录占用），'
                                       '这些记录保持原样。' % skipped)
            except Exception:
                pass
        return n, bk

    # ---------- 体检（后台静默 + 窗口共用） ----------
    def health_rows(self):
        """主线程读库；sqlite 连接不能跨线程，所以先取出来。"""
        return self.con.execute(
            'SELECT id, path, name, project, dur, size, fps, res, vol FROM items').fetchall()

    def health_compute(self, rows):
        """纯文件系统运算，可在子线程跑。返回汇总 dict。"""
        _VOL_CACHE.clear()          # 体检同理：避免拿旧卷号下结论
        miss, nothumb, live = [], [], []
        for row in rows:
            iid, path, name, proj, dur, size, fps, res = row[:8]
            vol = row[8] if len(row) > 8 else ''
            if not os.path.exists(path):
                miss.append((iid, path, name, proj))
                continue
            live.append((iid, path, name, proj, dur, size, fps, res, vol))
            try:
                key = hashlib.md5((path + str(os.path.getmtime(path)) + '|520')
                                  .encode('utf-8', 'ignore')).hexdigest()
                if not os.path.exists(os.path.join(TH, key + '.jpg')):
                    nothumb.append((iid, path, name))
            except Exception:
                pass
        buckets = {}
        for it in live:
            if not it[5]:
                continue        # 尺寸未知，无法可靠判重
            buckets.setdefault((it[5], it[6] or ''), []).append(it)
        dups = []
        for _, group in buckets.items():
            group = sorted(group, key=lambda x: x[4] or 0)
            used = [False] * len(group)
            for i in range(len(group)):
                if used[i]:
                    continue
                cl = [group[i]]
                for j in range(i + 1, len(group)):
                    if abs((group[j][4] or 0) - (group[i][4] or 0)) <= 0.5:
                        cl.append(group[j])
                        used[j] = True
                if len(cl) > 1:
                    dups.append(cl)
        sig = {}
        for it in live:
            if not it[5]:
                continue        # 尺寸未知，不参与「单副本」判断
            sig.setdefault((it[5], round(it[4] or 0)), []).append(it)
        vol_bad = []
        for it in live:
            stored = it[8] if len(it) > 8 else ''
            if vol_state(it[1], stored) == 'mismatch':
                vol_bad.append(it)
        single = {}
        for it in live:
            if not it[5]:
                continue
            if len(sig.get((it[5], round(it[4] or 0)), [])) == 1:
                single.setdefault(drive_of(it[1]) or '(无盘符)', []).append(it)
        return {'total': len(rows), 'missing': miss, 'dups': dups, 'single': single,
                'nothumb': nothumb, 'vol': vol_bad}

    @staticmethod
    def health_counts(rep):
        return (len(rep['missing']), len(rep['dups']),
                sum(len(v) for v in rep['single'].values()), len(rep['nothumb']))

    def disk_period_days(self):
        try:
            return int(float(self.get_setting('disk_period', '30') or 0))
        except Exception:
            return 30

    def disk_last_check(self):
        try:
            return float(self.get_setting('disk_last_check', '0') or 0)
        except Exception:
            return 0.0

    def check_disk_reminder(self, popup=False):
        """看一眼体检周期到没到：挂状态条，必要时弹窗（启动时 popup=True）。"""
        period = self.disk_period_days()
        if period <= 0:
            try:
                self.disk_chip.pack_forget()
            except Exception:
                pass
            return
        last = self.disk_last_check()
        days = int((time.time() - last) / 86400) if last else 9999
        if last and days < period:
            try:
                self.disk_chip.pack_forget()
            except Exception:
                pass
            return
        text = '磁盘体检：从未检查' if not last else '磁盘体检超期 %d 天' % days
        try:
            self.disk_chip.config(text=text, bg='#2a2113', fg='#f0b429')
            self.disk_chip.pack(side='right', padx=(0, 6), pady=11)
        except Exception as e:
            log('disk chip err %s' % e)
        log('disk reminder: %s (period=%d days)' % (text, period))
        if popup and not getattr(self, '_disk_popup_shown', False):
            try:
                snooze = float(self.get_setting('disk_snooze_until', '0') or 0)
            except Exception:
                snooze = 0.0
            if time.time() >= snooze and not self._disk_health_open():
                self._disk_popup_shown = True
                self._disk_reminder_popup(days, last, period)

    def _disk_health_open(self):
        """已经有任何弹窗开着（体检/修复/拷卡…）就别再叠一个提醒。"""
        try:
            return any(isinstance(w, tk.Toplevel) and w.winfo_exists()
                       for w in self.root.winfo_children())
        except Exception:
            return False

    def _disk_reminder_popup(self, days, last, period):
        """到期弹窗：磁盘坏了丢的是全部素材，不能只靠一个小角标。"""
        dlg = SW.Toplevel(self.root)
        dlg.title('磁盘该体检了')
        dlg.configure(bg=BG)
        W, H = z(560), z(300)
        sw_, sh_ = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw_ - W) // 2, (sh_ - H) // 2 - z(60)))
        try:
            dlg.transient(self.root)
            dlg.grab_set()
            dlg.lift()
            dlg.attributes('-topmost', True)
            dlg.after(300, lambda: dlg.attributes('-topmost', False))
            dlg.focus_force()
        except Exception:
            pass

        SW.Label(dlg, text='磁盘该体检了', bg=BG, fg=FG,
                 font=('Microsoft YaHei', 14, 'bold')).pack(anchor='w', padx=z(20), pady=(z(16), z(4)))
        if last:
            when = '上次检查是 %s，已经 %d 天' % (time.strftime('%Y-%m-%d', time.localtime(last)), days)
        else:
            when = '这台机器还没做过磁盘体检'
        SW.Label(dlg, text=when + '，设定的周期是 %d 天。' % period, bg=BG, fg=BTN_FG,
                 font=('Microsoft YaHei', 10)).pack(anchor='w', padx=z(20))
        SW.Label(dlg, text='磁盘出现坏块时，素材库里的标签、评分都还在，但文件可能已经读不出来了。\n'
                           '体检会读一遍库里的文件，把读不出来的挑出来——趁还来得及备份。',
                 bg=BG, fg=DIM, font=('Microsoft YaHei', 9), justify='left',
                 wraplength=z(500)).pack(anchor='w', padx=z(20), pady=(z(10), 0))

        bar = SW.Frame(dlg, bg=BG)
        bar.pack(side='bottom', fill='x', padx=z(20), pady=z(16))

        def go():
            try:
                dlg.grab_release()
            except Exception:
                pass
            dlg.destroy()
            self.open_disk_health()

        def later():
            self.set_setting('disk_snooze_until', time.time() + 86400)
            try:
                dlg.grab_release()
            except Exception:
                pass
            dlg.destroy()

        def mute_cycle():
            self.set_setting('disk_snooze_until', time.time() + max(1, period) * 86400)
            try:
                dlg.grab_release()
            except Exception:
                pass
            dlg.destroy()

        SW.Button(bar, text='立即体检', command=go, bg='#238636', fg='white', relief='flat',
                  font=('Microsoft YaHei', 10), padx=z(18), pady=z(6), bd=0,
                  cursor='hand2').pack(side='right')
        SW.Button(bar, text='明天再说', command=later, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 10), padx=z(14), pady=z(6), bd=0,
                  cursor='hand2').pack(side='right', padx=z(8))
        SW.Button(bar, text='本周期不再提醒', command=mute_cycle, bg=BTN, fg=DIM,
                  relief='flat', font=('Microsoft YaHei', 9), padx=z(12), pady=z(6), bd=0,
                  cursor='hand2').pack(side='left')

    def start_health_bg(self):
        """启动后台静默体检：只更新状态条，不弹窗、不阻塞。"""
        if self.get_setting('health_on_start', '1') != '1':
            return
        self._set_chip('库健康：扫描中…', '#8b949e', '#1c2229')

        rows = self.health_rows()          # 主线程查库（sqlite 连接不能跨线程）

        def work():
            return self.health_compute(rows)

        def done(rep):
            if not rep:
                self._set_chip('库健康：扫描失败', '#f0b429', '#2a2113')
                return
            self.health = rep
            txt, fg, bg = self._chip_for(rep)
            self._set_chip(txt, fg, bg)
        self.async_do(work, done)

    def startup_vol_hint(self):
        """有一批记录没有卷序列号、但文件此刻都在 → 提示补记（否则换盘那天才暴露）。"""
        rows = self.con.execute("SELECT id, path FROM items WHERE COALESCE(vol,'')=''").fetchall()

        def work():
            return sum(1 for _, p in rows if os.path.exists(p))

        def done(n):
            if not n:
                return
            try:
                self.vol_chip.config(text='卷序列号未记录 %d 条' % n)
                self.vol_chip.pack(side='right', padx=(0, 6), pady=11)
            except Exception as e:
                log('vol chip err %s' % e)

        self.async_do(work, done)

    def _startup_disk_reminder(self):
        try:
            self.check_disk_reminder(popup=True)
        except Exception as e:
            log('disk reminder err %s' % e)

    @staticmethod
    def _chip_for(rep):
        """根据体检结果给出状态条文字与配色（start_health_bg / toggle_auto 共用）。"""
        miss = len(rep.get('missing') or [])
        dups = len(rep.get('dups') or [])
        single = sum(len(v) for v in (rep.get('single') or {}).values())
        voln = len(rep.get('vol') or [])
        if miss or dups or single or voln:
            txt = '缺盘 %d · 单副本 %d · 重复 %d' % (miss, single, dups)
            if voln:
                txt += ' · 卷不符 %d' % voln
            return txt, '#f0b429', '#2a2113'
        return '库健康：正常', '#7ee787', '#12261a'

    def _set_chip(self, text, fg, bg):
        self._chip_bg = bg
        try:
            self.chip.config(text=text, fg=fg, bg=bg)
            if text:
                self.chip.pack(side='right', padx=(0, 8), pady=11)
            else:
                self.chip.pack_forget()
        except Exception as e:
            log('chip err %s' % e)

    # ---------- 素材体检 ----------
    def open_health(self, prefetched=None):
        try:
            self.set_setting('guide_health_done', 1)
        except Exception:
            pass
        dlg = SW.Toplevel(self.root)
        dlg.title('素材体检')
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = min(z(920), sw - z(120)), min(z(660), sh - z(120))
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw - W) // 2, (sh - H) // 2))
        dlg.configure(bg=BG)
        self.popup(dlg)
        SW.Label(dlg, text='素材体检', bg=BG, fg=FG, font=('Microsoft YaHei', 13, 'bold')).pack(
            anchor='w', padx=18, pady=(14, 2))
        SW.Label(dlg, text='只读扫描，不删不改；「仅一份副本」按同盘同尺寸同时长推断，仅供参考',
                 bg=BG, fg=DIM, font=('Microsoft YaHei', 8)).pack(anchor='w', padx=18)

        tiles = {}
        row = SW.Frame(dlg, bg=BG)
        row.pack(fill='x', padx=18, pady=(10, 6))
        for key, name in (('missing', '缺文件'), ('dups', '疑似重复'), ('single', '仅一份副本'),
                          ('nothumb', '无缩略图'), ('vol', '卷不符')):
            box = SW.Frame(row, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
            box.pack(side='left', fill='x', expand=True, padx=(0, 8))
            SW.Label(box, text=name, bg=PANEL, fg=FG, font=('Microsoft YaHei', 9), anchor='w').pack(
                fill='x', padx=10, pady=(6, 0))
            v = SW.Label(box, text='—', bg=PANEL, fg=FG, font=('Microsoft YaHei', 16, 'bold'), anchor='w')
            v.pack(fill='x', padx=10, pady=(0, 6))
            tiles[key] = v

        txt = SW.Text(dlg, bg=BG, fg=BTN_FG, relief='flat', font=('Microsoft YaHei', 9))
        txt.pack(fill='both', expand=True, padx=18, pady=6)

        state = {'report': None, 'busy': False}

        def put(msg):
            txt.insert('end', msg + '\n')
            txt.see('end')

        def scan():
            if state['busy']:
                return
            state['busy'] = True
            txt.delete('1.0', 'end')
            put('扫描中…')

            rows = self.health_rows()      # 主线程查库

            def work():
                return self.health_compute(rows)

            def done(rep):
                state['busy'] = False
                state['report'] = rep
                self.health = rep
                tiles['missing'].config(text=str(len(rep['missing'])), fg='#f0b429')
                tiles['dups'].config(text='%d 组' % len(rep['dups']), fg=ACCENT)
                tiles['single'].config(text=str(sum(len(v) for v in rep['single'].values())), fg='#f78166')
                tiles['nothumb'].config(text=str(len(rep['nothumb'])), fg=BTN_FG)
                voln = len(rep.get('vol') or [])
                tiles['vol'].config(text=str(voln), fg=('#ff7b72' if voln else '#8b949e'))
                txt.delete('1.0', 'end')
                put('共 %d 条记录' % rep['total'])
                put('')
                if rep.get('vol'):
                    put('【卷不符】%d 条 —— 盘符还是那个，但盘换了（内容可能不是原来那批）' % len(rep['vol']))
                    for it in rep['vol'][:8]:
                        put('  %s  %s' % (drive_of(it[1]), os.path.basename(it[1])))
                    put('')
                put('【缺文件】%d 条' % len(rep['missing']))
                byd = {}
                for it in rep['missing']:
                    byd.setdefault(drive_of(it[1]) or '(无盘符)', []).append(it)
                for dn, its in sorted(byd.items()):
                    put('  %s  %d 条%s' % (dn, len(its),
                                           '（盘未连接）' if dn.endswith(':') and dn not in existing_drives() else ''))
                put('')
                put('【疑似重复】%d 组' % len(rep['dups']))
                for g in rep['dups'][:6]:
                    put('  ' + ' | '.join(os.path.basename(x[1]) for x in g[:3]) + (' …' if len(g) > 3 else ''))
                put('')
                put('【仅一份副本】%d 条' % sum(len(v) for v in rep['single'].values()))
                for dn, its in sorted(rep['single'].items(), key=lambda kv: -len(kv[1])):
                    gb = sum((x[5] or 0) for x in its) / 1073741824.0
                    put('  %s  %d 条  %.1f GB' % (dn, len(its), gb))
                put('')
                put('【无缩略图】%d 条（进过详情页会自动补）' % len(rep['nothumb']))
                put('')
                put('注意：缺盘的 %d 条没有参与重复/副本比对（文件不在，比不了）。' % len(rep['missing']))
                put('提示：单副本不等于没有备份，只是本库里找不到同名同尺寸的第二份。')
            self.async_do(work, done)

        def export():
            rep = state['report']
            if not rep:
                messagebox.showinfo('素材体检', '请先扫描一遍。')
                return
            try:
                rdir = os.path.join(APP_DIR, 'reports')
                os.makedirs(rdir, exist_ok=True)
                fp = os.path.join(rdir, 'report-%s.csv' % time.strftime('%Y%m%d-%H%M%S'))
                with open(fp, 'w', encoding='utf-8-sig', newline='') as fh:
                    import csv
                    w = csv.writer(fh)
                    w.writerow(['类型', '项目', '文件名', '路径', '大小MB'])
                    for it in (rep.get('vol') or []):
                        w.writerow(['卷不符（盘符被别的盘占用）', it[3], os.path.basename(it[1]), it[1], ''])
                    for it in rep['missing']:
                        w.writerow(['缺文件', it[3], it[2], it[1], ''])
                    for g in rep['dups']:
                        for it in g:
                            w.writerow(['疑似重复', it[3], os.path.basename(it[1]), it[1],
                                        round((it[5] or 0) / 1048576, 1)])
                    for dn, its in rep['single'].items():
                        for it in its:
                            w.writerow(['仅一份副本', it[3], os.path.basename(it[1]), it[1],
                                        round((it[5] or 0) / 1048576, 1)])
                put('已导出 → ' + fp)
                dlg.lift()
            except Exception as e:
                messagebox.showerror('导出失败', str(e))

        bar = SW.Frame(dlg, bg=BG)
        bar.pack(fill='x', padx=18, pady=(0, 12))
        SW.Button(bar, text='重新扫描', command=scan, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=14, pady=5, bd=0, cursor='hand2').pack(side='right', padx=6)
        SW.Button(bar, text='导出 CSV', command=export, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=14, pady=5, bd=0, cursor='hand2').pack(side='right', padx=6)
        SW.Button(bar, text='关闭', command=dlg.destroy, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=14, pady=5, bd=0, cursor='hand2').pack(side='left')
        v_auto = tk.BooleanVar(value=(self.get_setting('health_on_start', '1') == '1'))

        def toggle_auto():
            on = bool(v_auto.get())
            self.set_setting('health_on_start', '1' if on else '0')
            if not on:
                self._set_chip('', DIM, '#1c2229')
            elif self.health:
                txt, fg, bg = self._chip_for(self.health)
                self._set_chip(txt, fg, bg)
        SW.Checkbutton(bar, text='启动时自动体检', variable=v_auto, command=toggle_auto, bg=BG, fg=BTN_FG,
                       selectcolor='#1f6feb', activebackground=BG, activeforeground='white',
                       font=('Microsoft YaHei', 8), bd=0, highlightthickness=0).pack(side='left', padx=(14, 0))
        if prefetched:
            dlg.after(50, lambda: (state.update({'report': prefetched}),
                                   tiles['missing'].config(text=str(len(prefetched['missing']))),
                                   tiles['dups'].config(text='%d 组' % len(prefetched['dups'])),
                                   tiles['single'].config(
                                       text=str(sum(len(v) for v in prefetched['single'].values()))),
                                   tiles['nothumb'].config(text=str(len(prefetched['nothumb'])), fg=BTN_FG)))
        dlg.after(200, scan)

    # ---------- 使用教程（引导式） ----------
    GUIDE_STEPS = [
        ('先把素材纳进来', [
            '点工具栏「扫描文件夹」，选你放素材的总目录（比如 D:\\素材）。',
            '里面的每个子文件夹会变成一个「项目」，以后按项目看、按项目打标都靠它。',
            '素材在硬盘之间搬过位置、出现红字「盘符已换」？用「工具 ▾ → 修复路径」。',
        ], '现在扫描', 'scan'),
        ('从卡里拷一趟', [
            '点「拷卡」，选源目录（SD 卡 / 相机文件夹）和目标项目。',
            '勾上「校验」会边拷边比对大小，拷完还能当场逐条打标。',
            '拷完源卡先别格式化：库里的记录指着文件名，删太早会变成「缺文件」。',
        ], '打开拷卡', 'card'),
        ('打标：1–5 打分，P 精选，X 废片', [
            '点开一条素材，空格或双击预览画面开始播放，边看边按数字打分。',
            '0 清除评分，← → 换上下一条，Enter 也能打开。',
            '一次过很多条：多选 → 「批量打标」，每张都会弹大图让你打。',
        ], None, None),
        ('找到你要的那条', [
            '素材页有 类型 / 分辨率 / 评分 / 机型 / 色彩 / 景别 / 机位 几行筛选项，可以叠着用。',
            '顶栏搜索框认 文件名 / 标签 / 备注；右边「搜索：本项」能切成全库搜。',
            '排序里「最近更新」按拍摄时间，「手动顺序」是你自己拖出来的顺序。',
        ], None, None),
        ('U 盘和别的库', [
            '「我的U盘」是只读浏览：双击卡片看大图，右键能拷单条或一整项到本机，不动对方的库。',
            '要搬整库？插上 U 盘点「工具 ▾ → 部署到U盘」，会带上库和缩略图。',
        ], '打开我的U盘', 'usb'),
        ('放心用：能撤、能查', [
            'Ctrl+Z 撤销评分 / 标签 / 批量改动；清理类操作会先备份数据库。',
            '「工具 ▾ → 体检」查缺文件、疑似重复、仅一份副本；相似图堆了用「相似图查重」。',
            'F1 随时回到这个引导，完整文字版点「完整教程」。',
        ], '跑一次体检', 'health'),
    ]

    GUIDE_TASKS = [
        ('把素材纳进来', '点工具栏「扫描文件夹」，选你放素材的根目录（比如 D:\\素材）', 'scan', 'items'),
        ('从卡里拷一趟', '插上卡点「拷卡」，拷完成功就自动打勾', 'card', 'card'),
        ('给一条打个分', '点开一条素材，按 1–5 打分（0 清除）', None, 'rated'),
        ('用一次筛选或搜索', '在素材页点任意筛选项，或在搜索框打两个字', None, 'filter'),
        ('看看 U 盘里的库', '点「我的U盘」浏览一下；没插 U 盘就「跳过这步」', 'usb', 'usb'),
        ('跑一次体检或撤销一次', '「工具 ▾ → 体检」，或随便打个标再按 Ctrl+Z', 'health', 'health'),
    ]

    def _guide_flag(self, name):
        """settings 里存的是字符串，'0' 也得当成没做过。"""
        try:
            return str(self.get_setting(name) or '0').strip() in ('1', 'True', 'true')
        except Exception:
            return False

    def _guide_done(self, key):
        """检测某一步是不是真做过了（不是看一眼就算）。"""
        try:
            if key == 'items':
                return self.con.execute('SELECT COUNT(*) FROM items').fetchone()[0] > 0
            if key == 'card':
                return self._guide_flag('guide_card_done')
            if key == 'rated':
                return self.con.execute(
                    'SELECT COUNT(*) FROM items WHERE COALESCE(rating,0)>0').fetchone()[0] > 0
            if key == 'filter':
                return bool(self.res_filter or getattr(self, 'rating_filter', '')
                            or self.cam_filter or self.cs_filter
                            or getattr(self, 'tag_filter', '') or (self.kw or '').strip())
            if key == 'usb':
                return self._guide_flag('guide_usb_done')
            if key == 'health':
                return self._guide_flag('guide_health_done') or self._guide_flag('guide_undo_done')
        except Exception as ex:
            cbexc(ex)
        return False

    def open_help(self):
        """互动式新手引导：小窗一直待命，你做完一步它自己打勾并往前走。"""
        old = getattr(self, '_guide_live', None)
        if old is not None:
            try:
                old.deiconify()
                old.lift()
                old.focus_force()
                return
            except Exception:
                self._guide_live = None
        import tkinter as tk
        tasks = self.GUIDE_TASKS
        acts = {'scan': self.scan_folder, 'card': self.open_card_copy,
                'usb': self.open_usb, 'health': self.open_health}
        dlg = SW.Toplevel(self.root)
        dlg.title('新手引导 · 跟着做')
        dlg.configure(bg=BG)
        dlg.transient(self.root)
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = z(408), min(z(578), sh - z(80))
        dlg.geometry('%dx%d+%d+%d' % (W, H, max(0, sw - W - z(48)), max(0, (sh - H) // 2)))
        dlg.minsize(z(340), z(430))
        self._guide_live = dlg

        try:
            _sk = (self.get_setting('guide_skip') or '').split(',')
        except Exception:
            _sk = []
        state = {'i': 0, 'skip': set(x.strip() for x in _sk if x.strip())}
        for i, (_t, _h, _a, key) in enumerate(tasks):
            if not self._guide_done(key):
                state['i'] = i
                break
        else:
            state['i'] = len(tasks)

        def on_close():
            try:
                self.set_setting('guide_step', state['i'])
            except Exception:
                pass
            self._guide_live = None
            try:
                dlg.destroy()
            except Exception:
                pass
        dlg.protocol('WM_DELETE_WINDOW', on_close)

        head = SW.Frame(dlg, bg=HEAD)
        head.pack(fill='x')
        SW.Label(head, text='新手引导', bg=HEAD, fg=FG,
                 font=('Microsoft YaHei', 13, 'bold')).pack(side='left', padx=z(14), pady=z(8))
        prog = SW.Label(head, text='', bg=HEAD, fg=ACCENT, font=('Microsoft YaHei', 10))
        prog.pack(side='left', padx=z(8))
        SW.Button(head, text='×', command=on_close, bg=HEAD, fg=DIM, relief='flat',
                  font=('Microsoft YaHei', 11), padx=z(8), bd=0,
                  cursor='hand2').pack(side='right')

        tip = SW.Label(dlg, text='做完一步，打勾了会自动跳到下一步', bg=BG, fg=DIM,
                       font=('Microsoft YaHei', 9), anchor='w')
        tip.pack(fill='x', padx=z(14), pady=(z(8), z(4)))
        lst = SW.Frame(dlg, bg=PANEL)
        lst.pack(fill='both', expand=True, padx=z(12))
        cur = SW.Frame(dlg, bg=BG)
        cur.pack(fill='x', padx=z(14), pady=(z(8), z(4)))
        foot = SW.Frame(dlg, bg=BG)
        foot.pack(side='bottom', fill='x', padx=z(12), pady=(z(4), z(12)))

        def goto(idx):
            state['i'] = max(0, min(len(tasks) - 1, idx))
            paint()

        def do_act():
            i = state['i']
            if i >= len(tasks):
                return
            a = tasks[i][2]
            fn = acts.get(a)
            if not fn:
                return
            self.set_setting('guide_step', i)
            try:
                fn()
            except Exception as ex:
                cbexc(ex)

        def skip():
            i = state['i']
            if i >= len(tasks):
                return
            state['skip'].add(tasks[i][3])
            try:
                self.set_setting('guide_skip', ','.join(sorted(state['skip'])))
            except Exception:
                pass
            goto(i + 1)

        def paint(auto=False):
            for w in lst.winfo_children():
                w.destroy()
            for w in cur.winfo_children():
                w.destroy()
            done = [self._guide_done(t[3]) or (t[3] in state['skip']) for t in tasks]
            n_ok = sum(1 for d in done if d)
            i = state['i']
            prog.config(text='%d / %d 步' % (n_ok, len(tasks)))
            for k, (title, hint, _a, key) in enumerate(tasks):
                rowf = SW.Frame(lst, bg=ACCENT if k == i and not done[k] else PANEL)
                rowf.pack(fill='x', pady=z(1))
                mark = '✓' if done[k] else ('•' if k == i else '○')
                SW.Label(rowf, text=mark, bg=rowf['bg'],
                         fg=TAG_FG if done[k] else (BTN_FG if k == i else DIM),
                         font=('Microsoft YaHei', 11, 'bold'),
                         width=3, anchor='center').pack(side='left', pady=z(7))
                SW.Label(rowf, text='%d. %s' % (k + 1, title), bg=rowf['bg'],
                         fg=BTN_FG if (k <= i or done[k]) else DIM,
                         font=('Microsoft YaHei', 10), anchor='w').pack(
                    side='left', fill='x', expand=True)
            if i >= len(tasks) or all(done):
                SW.Label(cur, text='六步都走通了', bg=BG, fg=TAG_FG,
                         font=('Microsoft YaHei', 12, 'bold')).pack(anchor='w')
                SW.Label(cur, text='以后想再看，按 F1。', bg=BG, fg=DIM,
                         font=('Microsoft YaHei', 9)).pack(anchor='w', pady=(z(2), 0))
                return
            title, hint, a, key = tasks[i]
            SW.Label(cur, text=hint, bg=BG, fg=FG, font=('Microsoft YaHei', 10),
                     anchor='nw', justify='left', wraplength=max(z(240), W - z(60))).pack(fill='x')
            brow = SW.Frame(cur, bg=BG)
            brow.pack(fill='x', pady=(z(6), 0))
            if a in acts:
                SW.Button(brow, text={1: '现在去扫描', 2: '打开拷卡', 5: '打开我的U盘',
                                      6: '跑一次体检'}.get(i + 1, '去做'), command=do_act,
                          bg=TAG_FG, fg='#ffffff', relief='flat', bd=0,
                          font=('Microsoft YaHei', 10, 'bold'), padx=z(12), pady=z(5),
                          cursor='hand2').pack(side='left')
            SW.Button(brow, text='跳过这步', command=skip, bg=PANEL, fg=DIM, relief='flat',
                      bd=0, font=('Microsoft YaHei', 9), padx=z(10), pady=z(5),
                      cursor='hand2').pack(side='left', padx=(z(8), 0))
            # 已经做完就等一拍自动前进
            if done[i]:
                if not auto:
                    dlg.after(500, lambda: goto(i + 1) if dlg.winfo_exists() else None)

        def tick():
            if not dlg.winfo_exists():
                return
            try:
                if state['i'] < len(tasks) and self._guide_done(tasks[state['i']][3]):
                    goto(state['i'] + 1)
            except Exception as ex:
                cbexc(ex)
            dlg.after(900, tick)
        dlg.after(900, tick)

        SW.Button(foot, text='高亮教程', command=self.start_tour, bg=TAG_FG, fg='#ffffff',
                  relief='flat', bd=0, font=('Microsoft YaHei', 9), padx=z(10), pady=z(5),
                  cursor='hand2').pack(side='left')
        SW.Button(foot, text='分步图解', command=self.open_help_steps, bg=PANEL, fg=FG,
                  relief='flat', bd=0, font=('Microsoft YaHei', 9), padx=z(10), pady=z(5),
                  cursor='hand2').pack(side='left')
        SW.Button(foot, text='完整教程', command=self.open_help_doc, bg=PANEL, fg=FG,
                  relief='flat', bd=0, font=('Microsoft YaHei', 9), padx=z(10), pady=z(5),
                  cursor='hand2').pack(side='left', padx=(z(8), 0))
        SW.Button(foot, text='收起', command=on_close, bg=PANEL, fg=DIM, relief='flat',
                  bd=0, font=('Microsoft YaHei', 9), padx=z(10), pady=z(5),
                  cursor='hand2').pack(side='right')
        try:
            dlg.attributes('-topmost', True)
        except Exception:
            pass
        dlg.lift()
        paint()

    # ---------------- 高亮指路教程（v1.34.0） ----------------
    TOUR_STEPS = [
        ('点这个「扫描文件夹」', '点它，弹出框的地址栏按 Ctrl+V（示例路径已复制），回车即可。',
         ['扫描文件夹'], 'items', '跳过'),
        ('这里就是你的项目', '一个子文件夹 = 一个项目；点卡片进去就是素材页。',
         ['进行中', '全部'], 'items', '跳过'),
        ('筛选就在这一行', '分辨率、机型、色彩、景别都能点，边点边缩范围。',
         ['分辨率'], 'filter', '跳过'),
        ('打分点这里', '也可以直接按数字键 1–5，给当前这条打分。',
         ['评分'], 'rated', '跳过'),
        ('U 盘里的库从这进', '插上盘点这里；没插盘就先跳过这一步。',
         ['我的U盘'], 'usb', '跳过'),
        ('杂项都在「工具」里', '体检、修复路径、清缓存、换主题都在这个菜单里。',
         ['工具 ▾'], 'health', '跳过'),
    ]

    def _tour_demo_dir(self):
        import tempfile
        return os.path.join(tempfile.gettempdir(), '台风素材库教程', '示例素材')

    def _tour_make_demo(self):
        """造一个假素材文件夹（临时目录）：两个子文件夹 = 两个项目。"""
        base = self._tour_demo_dir()
        try:
            if os.path.isdir(base):
                shutil.rmtree(base, ignore_errors=True)
            projs = ['海边项目', '街头项目']
            for p in projs:
                os.makedirs(os.path.join(base, p), exist_ok=True)
            made = 0
            for i, p in enumerate(projs):
                for k in range(2):
                    dst = os.path.join(base, p, '示例%02d.mp4' % (i * 2 + k + 1))
                    if FF:
                        cmd = [FF, '-y', '-hide_banner', '-loglevel', 'error',
                               '-f', 'lavfi', '-i', 'testsrc=size=1280x720:rate=25',
                               '-t', '3', '-pix_fmt', 'yuv420p', dst]
                        try:
                            subprocess.run(cmd, timeout=60, creationflags=CREATE_NO_WINDOW,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        except Exception:
                            pass
                    if not (os.path.exists(dst) and os.path.getsize(dst) > 0):
                        try:
                            dst = os.path.join(base, p, '示例%02d.jpg' % (i * 2 + k + 1))
                            img = Image.new('RGB', (1280, 720), (40 + 40 * i, 90, 140 + 30 * k))
                            img.save(dst, quality=88)
                        except Exception:
                            continue
                    made += 1
            return base if made else None
        except Exception as ex:
            cbexc(ex)
            return None

    def _tour_find(self, needles):
        """在窗口里按文字找控件（按钮/标签），找不到就退到主窗口。"""
        hit = []

        def walk(w, depth=0):
            if hit or depth > 12:
                return
            try:
                t = w.cget('text')
            except Exception:
                t = ''
            if t:
                for n in needles:
                    if n and n in str(t):
                        hit.append(w)
                        return
            try:
                kids = w.winfo_children()
            except Exception:
                kids = []
            for c in kids:
                walk(c, depth + 1)

        try:
            walk(self.root)
        except Exception:
            pass
        return hit[0] if hit else self.root

    def _tour_close(self):
        for b in (getattr(self, '_tour_bars', None) or []):
            try:
                b.destroy()
            except Exception:
                pass
        self._tour_bars = []
        for nm in ('_tour_ov', '_tour_bub'):
            w = getattr(self, nm, None)
            setattr(self, nm, None)
            if w is not None:
                try:
                    w.destroy()
                except Exception:
                    pass
        self._tour_state = None

    def _tour_cleanup(self):
        """删掉教程造的那些假素材（只动临时目录里的东西）。"""
        base = self._tour_demo_dir()
        try:
            rows = self.con.execute('SELECT id, path FROM items WHERE path LIKE ?',
                                    (base + '%',)).fetchall()
            for iid, p in rows:
                self.con.execute('DELETE FROM items WHERE id=?', (iid,))
            if rows:
                self.con.commit()
            shutil.rmtree(os.path.dirname(base), ignore_errors=True)
            log('tour demo cleaned: %d items' % len(rows))
            self._tour_close()          # 示例清掉就收工，别留个空教程窗
            return len(rows)
        except Exception as ex:
            cbexc(ex)
            return 0

    def start_tour(self):
        """高亮指路教程：假素材 + 一块半透明挡板 + 跟随目标控件的高亮框。"""
        self._tour_close()
        try:
            if getattr(self, '_guide_live', None) is not None:
                self._guide_live.destroy()
                self._guide_live = None
        except Exception:
            self._guide_live = None
        demo = self._tour_make_demo()
        if not demo:
            messagebox.showinfo('教程', '没造出示例素材（ffmpeg/Pillow 都不可用），教程先用文字版。')
            return
        try:
            self.set_setting('tour_demo_dir', demo)
        except Exception:
            pass
        try:
            self.root.clipboard_clear()          # 让用户能直接 Ctrl+V 粘到选目录框
            self.root.clipboard_append(demo)
        except Exception:
            pass
        steps = self.TOUR_STEPS
        st = {'i': 0, 'demo': demo}
        self._tour_state = st

        # 高亮框 = 四条独立的置顶细窗（比分层窗口可靠，且能穿透点击）
        bars = []
        for _ in range(4):
            b = tk.Toplevel(self.root)
            b.overrideredirect(True)
            b.configure(bg=ACCENT)
            try:
                b.attributes('-topmost', True)
            except Exception:
                pass
            bars.append(b)
            try:
                import ctypes as _ct
                _h = int(str(b.frame()), 16) if str(b.frame()).startswith('0x') else int(b.frame())
                _cur = _ct.windll.user32.GetWindowLongW(_h, -20)
                _ct.windll.user32.SetWindowLongW(_h, -20, _cur | 0x00000020)
            except Exception:
                pass
        self._tour_bars = bars
        self._tour_ov = None

        bub = tk.Toplevel(self.root)
        bub.overrideredirect(True)
        bub.configure(bg=PANEL)
        self._tour_bub = bub
        box = SW.Frame(bub, bg=PANEL, highlightthickness=z(1), highlightbackground=ACCENT)
        box.pack(fill='both', expand=True)
        SW.Label(box, text='新手教程', bg=PANEL, fg=ACCENT,
                 font=('Microsoft YaHei', 9, 'bold')).pack(anchor='w', padx=z(12), pady=(z(8), 0))
        step_lbl = SW.Label(box, text='', bg=PANEL, fg=DIM, font=('Microsoft YaHei', 8))
        step_lbl.pack(anchor='w', padx=z(12))
        title_lbl = SW.Label(box, text='', bg=PANEL, fg=FG,
                             font=('Microsoft YaHei', 11, 'bold'), anchor='w')
        title_lbl.pack(anchor='w', padx=z(12), pady=(z(4), z(2)))
        hint_lbl = SW.Label(box, text='', bg=PANEL, fg=BTN_FG, font=('Microsoft YaHei', 9),
                            anchor='w', justify='left', wraplength=300)
        hint_lbl.pack(anchor='w', padx=z(12))
        brow = SW.Frame(box, bg=PANEL)
        brow.pack(fill='x', padx=z(10), pady=(z(8), z(10)))
        nxt = SW.Button(brow, text='下一步', command=lambda: self._tour_next(1),
                        bg=ACCENT, fg='white', relief='flat', bd=0,
                        font=('Microsoft YaHei', 9, 'bold'), padx=z(12), pady=z(4),
                        cursor='hand2')
        nxt.pack(side='left')
        SW.Button(brow, text='结束教程', command=lambda: self._tour_next(999),
                  bg=PANEL, fg=DIM, relief='flat', bd=0, font=('Microsoft YaHei', 9),
                  padx=z(8), pady=z(4), cursor='hand2').pack(side='right')
        SW.Button(brow, text='清理示例', command=self._tour_cleanup, bg=PANEL, fg=DIM,
                  relief='flat', bd=0, font=('Microsoft YaHei', 9), padx=z(8), pady=z(4),
                  cursor='hand2').pack(side='right')
        self._tour_widgets = {'step': step_lbl, 'title': title_lbl, 'hint': hint_lbl,
                              'next': nxt}

        def paint():
            if not st.get('on'):
                pass
            i = st['i']
            if i >= len(steps):
                self._tour_finish()
                return
            title, hint, needles, key, _skip = steps[i]
            tgt = self._tour_find(needles)
            self._tour_widgets['step'].config(text='第 %d / %d 步' % (i + 1, len(steps)))
            self._tour_widgets['title'].config(text=title)
            try:
                self._tour_widgets['hint'].config(
                    text=hint, wraplength=max(z(120), z(336) - z(88)))
            except Exception:
                pass
            self._tour_widgets['next'].config(
                text='下一步' if i + 1 < len(steps) else '完成')
            try:
                rx, ry = self.root.winfo_rootx(), self.root.winfo_rooty()
                rw, rh = self.root.winfo_width(), self.root.winfo_height()
            except Exception:
                return
            try:
                tx = tgt.winfo_rootx() - rx
                ty = tgt.winfo_rooty() - ry
                tw = max(z(30), tgt.winfo_width())
                th = max(z(20), tgt.winfo_height())
            except Exception:
                tx, ty, tw, th = z(20), z(70), z(160), z(30)
            try:
                found = (tgt is not None and tgt is not self.root
                         and tgt.winfo_ismapped() and tgt.winfo_width() > 1
                         and tgt.winfo_height() > 1)
            except Exception:
                found = False
            pd = z(8)
            hx1, hy1 = max(0, tx - pd), max(0, ty - pd)
            hx2, hy2 = min(rw, tx + tw + pd), min(rh, ty + th + pd)
            bx1, by1 = rx + hx1, ry + hy1
            bx2, by2 = rx + hx2, ry + hy2
            # 四边：上、下、左、右各一条置顶细窗
            bw = max(z(2), 3)
            gx, gy = rx + hx1, ry + hy1
            geo = [
                (bx1, by1, max(1, hx2 - hx1), bw),                      # 上
                (bx1, by2 - bw, max(1, hx2 - hx1), bw),                 # 下
                (bx1, by1, bw, max(1, hy2 - hy1)),                      # 左
                (bx2 - bw, by1, bw, max(1, hy2 - hy1)),                 # 右
            ]
            for w, (x, y, ww, hh) in zip(bars, geo):
                try:
                    if found:
                        w.geometry('%dx%d+%d+%d' % (int(ww), int(hh), int(x), int(y)))
                    else:
                        w.geometry('1x1+%d+%d' % (int(rx), int(ry)))   # 找不到目标就收起来
                except Exception:
                    pass
            # 气泡贴着高亮框放：优先下方，放不下就上方
            try:
                bub.update_idletasks()
            except Exception:
                pass
            bw2 = z(336)
            bh2 = max(z(120), bub.winfo_reqheight())
            if found:
                bx = min(max(z(8), hx1), max(z(8), rw - bw2 - z(8)))
                by = hy2 + z(10)
                if by + bh2 > rh - z(4):
                    by = max(z(4), hy1 - bh2 - z(10))
            else:
                # 目标不在当前界面：气泡摆中间，别乱指
                bx = max(z(8), (rw - bw2) // 2)
                by = max(z(8), (rh - bh2) // 2)
            bub.geometry('%dx%d+%d+%d' % (bw2, bh2, rx + bx, ry + by))

        def tick():
            if not st.get('on') or st.get('i', 99) >= len(steps):
                return
            try:
                i = st['i']
                if self._guide_done(steps[i][3]):
                    self._tour_next(1)
                    return
            except Exception:
                pass
            try:
                bub.after(900, tick)
            except Exception:
                pass

        st['paint'] = paint
        try:
            ov.attributes('-topmost', True)
            bub.attributes('-topmost', True)
        except Exception:
            pass
        paint()
        bub.after(900, tick)

    def _tour_next(self, delta=1):
        st = getattr(self, '_tour_state', None)
        if not st:
            return
        if delta >= 999:
            self._tour_finish()
            return
        st['i'] = st.get('i', 0) + delta
        if st['i'] >= len(self.TOUR_STEPS):
            self._tour_finish()
            return
        try:
            fn = st.get('paint')
            if fn:
                fn()
        except Exception as ex:
            cbexc(ex)

    def _tour_finish(self):
        self._tour_close()
        try:
            self._tour_cleanup()
        except Exception:
            pass
        log('tour finished')

    def open_help_steps(self):
        """引导式教程：一步一张卡片，能直接点去做。"""
        dlg = SW.Toplevel(self.root)
        dlg.title('新手引导 · 台风素材库')
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = min(z(880), sw - z(120)), min(z(620), sh - z(120))
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw - W) // 2, (sh - H) // 2))
        dlg.configure(bg=BG)
        dlg.minsize(z(720), z(460))
        self.popup(dlg)

        steps = self.GUIDE_STEPS
        try:
            cur0 = int(self.get_setting('guide_step') or 0)
        except Exception:
            cur0 = 0
        state = {'i': max(0, min(len(steps) - 1, cur0))}

        head = SW.Frame(dlg, bg=HEAD)
        head.pack(fill='x')
        SW.Label(head, text='新手引导', bg=HEAD, fg=FG,
                 font=('Microsoft YaHei', 13, 'bold')).pack(side='left', padx=z(16), pady=z(9))
        prog_lbl = SW.Label(head, text='', bg=HEAD, fg=ACCENT, font=('Microsoft YaHei', 10))
        prog_lbl.pack(side='left', padx=z(10))

        def restart():
            state['i'] = 0
            paint()
        SW.Button(head, text='从第一步看', command=restart, bg=HEAD, fg=DIM, relief='flat',
                  font=('Microsoft YaHei', 9), padx=z(10), pady=z(4), bd=0,
                  cursor='hand2').pack(side='right', padx=z(8), pady=z(6))
        SW.Button(head, text='关闭', command=dlg.destroy, bg=HEAD, fg=DIM, relief='flat',
                  font=('Microsoft YaHei', 9), padx=z(10), pady=z(4), bd=0,
                  cursor='hand2').pack(side='right')

        foot = SW.Frame(dlg, bg=BG)
        foot.pack(side='bottom', fill='x', padx=z(14), pady=(z(6), z(12)))
        mainrow = SW.Frame(dlg, bg=BG)
        mainrow.pack(fill='both', expand=True, padx=z(14), pady=(z(12), z(6)))
        nav = SW.Frame(mainrow, bg=PANEL, width=z(212))
        nav.pack(side='left', fill='y')
        nav.pack_propagate(False)
        card = SW.Frame(mainrow, bg=BG)
        card.pack(side='left', fill='both', expand=True, padx=(z(14), 0))

        step_labels = []
        for i, (title, _b, _al, _ak) in enumerate(steps):
            lb = SW.Label(nav, text='%d. %s' % (i + 1, title), bg=PANEL, fg=DIM,
                          font=('Microsoft YaHei', 9), anchor='w', justify='left',
                          wraplength=z(180), padx=z(10), pady=z(8), cursor='hand2')
            lb.pack(fill='x')
            lb.bind('<Button-1>', lambda e, ii=i: (state.__setitem__('i', ii), paint()))
            lb.bind('<Enter>', lambda e, w=lb: w.config(bg=HEAD))
            lb.bind('<Leave>', lambda e, w=lb: w.config(bg=(ACCENT if state['i'] == step_labels.index(w) else PANEL)))
            step_labels.append(lb)

        title_lbl = SW.Label(card, text='', bg=BG, fg=FG, font=('Microsoft YaHei', 15, 'bold'),
                             anchor='w', justify='left', wraplength=z(560))
        title_lbl.pack(fill='x', pady=(z(6), z(8)))
        body_box = SW.Frame(card, bg=BG)
        body_box.pack(fill='both', expand=True)

        def _rewrap(_e=None):
            try:
                w = max(z(200), body_box.winfo_width() - z(40))
            except Exception:
                return
            for rowf in body_box.winfo_children():
                for c in rowf.winfo_children():
                    try:
                        if str(c.cget('text')) == '•':
                            continue
                        c.config(wraplength=w)
                    except Exception:
                        pass
        body_box.bind('<Configure>', _rewrap)

        def run_action(kind):
            try:
                dlg.destroy()
            except Exception:
                pass
            fn = {'scan': self.scan_folder, 'card': self.open_card_copy,
                  'usb': self.open_usb, 'health': self.open_health,
                  'dedupe': self.open_dedupe}.get(kind)
            if fn:
                try:
                    fn()
                except Exception as ex:
                    cbexc(ex)
        act_btn = SW.Button(foot, text='', bg='#238636', fg='white', relief='flat',
                            font=('Microsoft YaHei', 9), padx=z(14), pady=z(6), bd=0,
                            cursor='hand2')
        act_btn.pack(side='left')

        try:
            self.set_setting('guide_done', 1)
        except Exception:
            pass

        def goto(delta):
            state['i'] = max(0, min(len(steps) - 1, state['i'] + delta))
            paint()
        pre_btn = SW.Button(foot, text='上一步', command=lambda: goto(-1), bg=BTN, fg=BTN_FG,
                            relief='flat', font=('Microsoft YaHei', 9), padx=z(14), pady=z(6),
                            bd=0, cursor='hand2')
        pre_btn.pack(side='right', padx=(z(8), 0))
        nxt_btn = SW.Button(foot, text='下一步', command=lambda: goto(1), bg=ACCENT, fg='white',
                            relief='flat', font=('Microsoft YaHei', 9), padx=z(14), pady=z(6),
                            bd=0, cursor='hand2')
        nxt_btn.pack(side='right', padx=(z(8), 0))
        doc_btn = SW.Button(foot, text='完整教程', command=lambda: (dlg.destroy(), self.open_help_doc()),
                            bg=BTN, fg=BTN_FG, relief='flat', font=('Microsoft YaHei', 9),
                            padx=z(14), pady=z(6), bd=0, cursor='hand2')
        doc_btn.pack(side='right', padx=(z(8), 0))

        def paint():
            i = state['i']
            title, bullets, alabel, akind = steps[i]
            prog_lbl.config(text='第 %d / %d 步' % (i + 1, len(steps)))
            title_lbl.config(text=title)
            for w in body_box.winfo_children():
                w.destroy()
            for b in bullets:
                rowf = SW.Frame(body_box, bg=BG)
                rowf.pack(fill='x', pady=(0, z(12)))
                SW.Label(rowf, text='•', bg=BG, fg=ACCENT, font=('Microsoft YaHei', 10),
                         anchor='n').pack(side='left', padx=(z(2), z(8)))
                txt = SW.Label(rowf, text=b, bg=BG, fg=BTN_FG, font=('Microsoft YaHei', 10),
                               anchor='nw', justify='left')
                txt.pack(side='left', fill='x', expand=True)
                try:
                    txt.config(wraplength=max(z(200), body_box.winfo_width() - z(40)))
                except Exception:
                    txt.config(wraplength=z(520))
            _rewrap()
            for j, lb in enumerate(step_labels):
                if j == i:
                    lb.config(fg=FG, bg=ACCENT, font=('Microsoft YaHei', 9, 'bold'))
                elif j < i:
                    lb.config(fg=TAG_FG, bg=PANEL, font=('Microsoft YaHei', 9),
                              text='✓ %d. %s' % (j + 1, steps[j][0]))
                else:
                    lb.config(fg=DIM, bg=PANEL, font=('Microsoft YaHei', 9))
            if alabel and akind:
                act_btn.config(text=alabel, command=lambda k=akind: run_action(k))
                act_btn.pack(side='left')
            else:
                act_btn.pack_forget()
            pre_btn.config(state=('normal' if i > 0 else 'disabled'),
                           fg=(BTN_FG if i > 0 else DIM))
            if i >= len(steps) - 1:
                nxt_btn.config(text='知道了', bg='#238636', command=dlg.destroy)
            else:
                nxt_btn.config(text='下一步', bg=ACCENT, command=lambda: goto(1))
            try:
                self.set_setting('guide_step', i)
            except Exception:
                pass

        paint()
        dlg.bind('<Escape>', lambda e: dlg.destroy())
        dlg.bind('<Right>', lambda e: goto(1))
        dlg.bind('<Left>', lambda e: goto(-1))

    def open_help_doc(self):
        """完整文字版教程（原来的长文档）。"""
        dlg = SW.Toplevel(self.root)
        dlg.title('使用教程 · 台风素材库')
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = min(z(900), sw - z(120)), min(z(820), sh - z(120))
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw - W) // 2, (sh - H) // 2))
        dlg.configure(bg=BG)
        self.popup(dlg)
        head = SW.Frame(dlg, bg=HEAD)
        head.pack(fill='x')
        SW.Label(head, text='使用教程', bg=HEAD, fg=FG,
                 font=('Microsoft YaHei', 12, 'bold')).pack(side='left', padx=z(16), pady=z(8))
        SW.Label(head, text='F1 随时打开 · 完整版另见部署目录的 使用教程.md', bg=HEAD, fg=DIM,
                 font=('Microsoft YaHei', 8)).pack(side='right', padx=z(16))
        wrap = SW.Frame(dlg, bg=BG)
        wrap.pack(fill='both', expand=True, padx=z(14), pady=z(10))
        vsb = SW.Scrollbar(wrap, orient='vertical')
        vsb.pack(side='right', fill='y')
        body = SW.Text(wrap, bg=BG, fg=BTN_FG, relief='flat', wrap='word',
                       font=('Microsoft YaHei', 10), padx=z(14), pady=z(10), spacing1=z(2),
                       spacing3=z(4), yscrollcommand=vsb.set)
        body.pack(side='left', fill='both', expand=True)
        vsb.config(command=body.yview)
        body.tag_config('h1', font=('Microsoft YaHei', 15, 'bold'), foreground=FG,
                        spacing1=z(6), spacing3=z(6))
        body.tag_config('h2', font=('Microsoft YaHei', 11, 'bold'), foreground=ACCENT,
                        spacing1=z(10), spacing3=z(2))
        body.tag_config('bullet', lmargin1=z(18), lmargin2=z(32), spacing1=z(1))
        body.tag_config('mono', font=('Consolas', 9), lmargin1=z(18), lmargin2=z(18))
        for line in HELP_TEXT.split('\n'):
            t = line.rstrip().replace('**', '')
            if t.startswith('|'):
                if set(t.replace('|', '').strip()) <= set('-: '):      # 表格分隔行
                    continue
                cells = [c.strip() for c in t.strip('|').split('|')]
                body.insert('end', '  ·  '.join(cells) + '\n', 'mono')
            elif t.startswith('# '):
                body.insert('end', t[2:] + '\n', 'h1')
            elif t.startswith('## '):
                body.insert('end', t[3:] + '\n', 'h2')
            elif t.startswith('- '):
                body.insert('end', '• ' + t[2:] + '\n', 'bullet')
            else:
                body.insert('end', t + '\n')
        body.config(state='disabled')
        SW.Button(dlg, text='关闭', command=dlg.destroy, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=z(16), pady=z(5), bd=0,
                  cursor='hand2').pack(pady=(0, z(10)))
        dlg.bind('<Escape>', lambda e: dlg.destroy())

    # ---------- 关于 / 更新日志 ----------
    def open_about(self):
        dlg = SW.Toplevel(self.root)
        dlg.title('关于')
        dlg.geometry('%dx%d+%d+%d' % (z(580), z(580), self.root.winfo_rootx() + z(220), self.root.winfo_rooty() + z(100)))
        dlg.configure(bg=BG)
        self.popup(dlg)
        # 按钮先 pack 到底部，避免被更新日志挤出去
        bottom = SW.Frame(dlg, bg=BG)
        bottom.pack(side='bottom', fill='x', padx=22, pady=(6, 14))
        SW.Button(bottom, text='使用教程', command=self.open_help, bg=ACCENT, fg='white', relief='flat',
                  font=('Microsoft YaHei', 9), padx=16, pady=5, bd=0, cursor='hand2').pack(side='left')
        SW.Button(bottom, text='关闭', command=dlg.destroy, bg=BTN, fg=BTN_FG, relief='flat',
                  font=('Microsoft YaHei', 9), padx=16, pady=5, bd=0, cursor='hand2').pack(side='right')

        SW.Label(dlg, text='台风素材库', bg=BG, fg=FG, font=('Microsoft YaHei', 18, 'bold')).pack(
            anchor='w', padx=22, pady=(18, 0))
        SW.Label(dlg, text='v%s   ·   构建 %s' % (VERSION, BUILD), bg=BG, fg=ACCENT,
                 font=('Microsoft YaHei', 10)).pack(anchor='w', padx=22, pady=(2, 8))
        n = self.con.execute("SELECT COUNT(*), COUNT(DISTINCT COALESCE(project,'未分类')) FROM items").fetchone()
        SW.Label(dlg, text='库内 %d 个项目 / %d 条素材' % (n[1], n[0]), bg=BG, fg=DIM,
                 font=('Microsoft YaHei', 9)).pack(anchor='w', padx=22)
        SW.Label(dlg, text='数据目录：' + APP_DIR, bg=BG, fg=DIM, font=('Microsoft YaHei', 8),
                 wraplength=500, justify='left').pack(anchor='w', padx=22, pady=(2, 8))
        SW.Label(dlg, text='更新日志', bg=BG, fg=FG, font=('Microsoft YaHei', 10, 'bold')).pack(
            anchor='w', padx=22, pady=(2, 4))

        box = SW.Frame(dlg, bg=PANEL)
        box.pack(fill='both', expand=True, padx=22, pady=(0, 4))
        vsb = SW.Scrollbar(box, orient='vertical')
        vsb.pack(side='right', fill='y')
        txt = SW.Text(box, bg=PANEL, fg=BTN_FG, relief='flat', wrap='word',
                      font=('Microsoft YaHei', 8), padx=z(10), pady=z(8), yscrollcommand=vsb.set)
        txt.pack(side='left', fill='both', expand=True)
        vsb.config(command=txt.yview)
        txt.tag_config('ver', font=('Microsoft YaHei', 9, 'bold'), foreground='#9fd0ff', spacing1=z(8))
        txt.tag_config('ln', lmargin1=z(14), lmargin2=z(14), spacing3=z(2))
        for ver, date, lines in CHANGELOG:
            txt.insert('end', '%s   %s\n' % (ver, date), 'ver')
            for ln in lines:
                txt.insert('end', '·  ' + ln.replace('\n', '') + '\n', 'ln')
        txt.insert('end', '\n')
        txt.config(state='disabled')
        dlg.bind('<Escape>', lambda e: dlg.destroy())

    # ==================== 剪辑清单（镜头表） ====================
    SHOT_ST = ('待补', '已拍', '未拍', '废')

    def _shots_load(self, project):
        try:
            rs = self.con.execute('SELECT id,seq,descr,status,note,cams FROM shots '
                                  'WHERE project=? ORDER BY COALESCE(ord,id)', (project,)).fetchall()
        except Exception as e:
            log('shots load err %s' % e)
            return []
        out = []
        for sid, seq, descr, status, note, cams in rs:
            try:
                cs = json.loads(cams or '[]')
            except Exception:
                cs = []
            if not cs:
                cs = [{}]
            out.append({'id': sid, 'seq': seq or '', 'desc': descr or '',
                        'status': status or '待补', 'note': note or '', 'cams': cs})
        return out

    def _shots_save(self, project, rows):
        """按 id upsert：行 id 不再每次保存都漂移，删掉的行才真删。"""
        try:
            keep = []
            for i, r in enumerate(rows):
                sid = r.get('id')
                cams = json.dumps(r.get('cams') or [], ensure_ascii=False)
                if sid:
                    self.con.execute('UPDATE shots SET seq=?, descr=?, status=?, note=?, cams=?, ord=? '
                                     'WHERE id=? AND project=?',
                                     (r.get('seq', ''), r.get('desc', ''), r.get('status', '待补'),
                                      r.get('note', ''), cams, i, sid, project))
                    keep.append(sid)
                else:
                    cur = self.con.execute('INSERT INTO shots(project,seq,descr,status,note,cams,ord) '
                                           'VALUES(?,?,?,?,?,?,?)',
                                           (project, r.get('seq', ''), r.get('desc', ''),
                                            r.get('status', '待补'), r.get('note', ''), cams, i))
                    r['id'] = cur.lastrowid
                    keep.append(cur.lastrowid)
            if keep:
                q = 'DELETE FROM shots WHERE project=? AND id NOT IN (%s)' % ','.join('?' * len(keep))
                self.con.execute(q, [project] + keep)
            else:
                self.con.execute('DELETE FROM shots WHERE project=?', (project,))
            self.con.commit()
        except Exception as e:
            log('shots save err %s' % e)

    def _shot_meta(self, mid):
        try:
            row = self.con.execute('SELECT name,path,dur,res FROM items WHERE id=?', (mid,)).fetchone()
        except Exception:
            row = None
        if not row:
            return None
        name, path, dur, res = row
        try:
            d = float(dur or 0)
        except Exception:
            d = 0.0
        if d <= 0:
            tag = '?'
        elif d < 60:
            tag = '%ds' % int(d)
        else:
            tag = '%d:%02d' % (int(d) // 60, int(d) % 60)
        return {'id': mid, 'name': name or os.path.basename(path or ''),
                'path': path or '', 'meta': '%s · %s' % (tag, (res or '?').replace('x', '×'))}

    def _shot_photo(self, mid, px):
        m = self._shot_meta(mid)
        if not m or not m['path'] or not os.path.exists(m['path']):
            return None
        try:
            fp = thumb(m['path'], z(px))
            if not fp:
                return None
            from PIL import Image as _I
            with _I.open(fp) as im:
                im = im.convert('RGB')
                im.thumbnail((px, px))
                return ImageTk.PhotoImage(im)
        except Exception:
            return None

    def _shots_project_items(self, project):
        try:
            return self.con.execute(
                'SELECT id,name,path,dur,res FROM items WHERE project=? '
                'ORDER BY COALESCE(sort_order,id)', (project,)).fetchall()
        except Exception:
            return []

    def _shots_pick(self, project, on_pick, parent=None):
        """选素材：缩略图网格，点一张就带回。可连点多次。"""
        items = self._shots_project_items(project)
        if not items:
            messagebox.showinfo('剪辑清单', '这个项目里还没有素材，先扫描/拷卡进来。', parent=parent)
            return
        dlg = SW.Toplevel(parent or self.root)
        dlg.title('选素材 · %s' % (project or '全库'))
        sw, sh = dlg.winfo_screenwidth(), dlg.winfo_screenheight()
        W, H = min(z(980), sw - z(100)), min(z(720), sh - z(100))
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw - W) // 2, (sh - H) // 2))
        dlg.configure(bg=BG)
        self.popup(dlg)
        bar = SW.Frame(dlg, bg=BG)
        bar.pack(fill='x', padx=14, pady=(12, 4))
        SW.Label(bar, text='点一张就加进去，可以连着点', bg=BG, fg=DIM,
                 font=('Microsoft YaHei', 9)).pack(side='left')
        ent = SW.Entry(bar, bg=HEAD, fg=FG, insertbackground=FG, relief='flat',
                       highlightthickness=1, highlightbackground=LINE, width=22)
        ent.pack(side='right')

        wrap = SW.Frame(dlg, bg=BG)
        wrap.pack(fill='both', expand=True, padx=14, pady=(4, 12))
        cv = SW.Canvas(wrap, bg=BG, highlightthickness=0)
        sb = SW.Scrollbar(wrap, command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        cv.pack(side='left', fill='both', expand=True)
        inner = SW.Frame(cv, bg=BG)
        _win = cv.create_window((0, 0), window=inner, anchor='nw')
        inner.bind('<Configure>', lambda e: cv.configure(scrollregion=cv.bbox('all')))
        cv.bind('<Configure>', lambda e: cv.itemconfig(_win, width=e.width))

        def bind_wheel(w):
            w.bind('<MouseWheel>', lambda e: (cv.yview_scroll(int(-e.delta / 120), 'units'), 'break')[-1])
            for c in w.winfo_children():
                bind_wheel(c)
        bind_wheel(inner)

        state = {'imgs': []}

        def render(flt=''):
            for c in inner.winfo_children():
                c.destroy()
            state['imgs'] = []
            n = 0
            cols = 4
            r = c = 0
            flt = flt.strip().lower()
            for (mid, name, path, dur, res) in items:
                if flt and flt not in (name or '').lower() and flt not in (path or '').lower():
                    continue
                ph = self._shot_photo(mid, z(150))
                if ph:
                    state['imgs'].append(ph)
                m = self._shot_meta(mid) or {'name': name, 'meta': ''}
                b = SW.Button(inner, text='%s\n%s' % (m['name'][:22], m['meta']), image=ph,
                              compound='top', bg=PANEL, fg=FG, relief='flat', bd=0,
                              font=('Microsoft YaHei', 8), width=(z(140)), cursor='hand2',
                              activebackground=HEAD,
                              command=lambda i=mid: (on_pick(i), dlg.destroy()))
                b.grid(row=r, column=c, padx=4, pady=4)
                c += 1
                n += 1
                if c >= cols:
                    c = 0
                    r += 1
            if n == 0:
                SW.Label(inner, text='没有匹配的素材', bg=BG, fg=DIM,
                         font=('Microsoft YaHei', 9)).grid(row=0, column=0, padx=10, pady=10)
            cv.yview_moveto(0)

        ent.bind('<KeyRelease>', lambda e: render(ent.get()))
        dlg.bind('<Escape>', lambda e: dlg.destroy())
        render()

    def open_shots(self, project=None):
        project = project if project is not None else getattr(self, 'project', '')
        if not project:
            messagebox.showinfo('剪辑清单', '先在左边点开一个项目，再打开剪辑清单。')
            return
        dlg = SW.Toplevel(self.root)
        dlg.title('剪辑清单 · %s' % project)
        sw, sh = dlg.winfo_screenwidth(), dlg.winfo_screenheight()
        W, H = min(z(1240), sw - z(80)), min(z(820), sh - z(80))
        dlg.geometry('%dx%d+%d+%d' % (W, H, (sw - W) // 2, (sh - H) // 2))
        dlg.configure(bg=BG)
        self.popup(dlg)

        rows = self._shots_load(project)
        if not rows:
            rows = [{'seq': '01', 'desc': '', 'status': '待补', 'note': '', 'cams': [{}]}]
        st = {'rows': rows, 'pro': False, 'imgs': []}

        head = SW.Frame(dlg, bg=HEAD)
        head.pack(fill='x')
        SW.Label(head, text='剪辑清单', bg=HEAD, fg=FG,
                 font=('Microsoft YaHei', 14, 'bold')).pack(side='left', padx=(16, 8), pady=12)
        SW.Label(head, text='·  ' + project, bg=HEAD, fg=DIM,
                 font=('Microsoft YaHei', 10)).pack(side='left')
        cnt = SW.Label(head, text='', bg=HEAD, fg=DIM, font=('Microsoft YaHei', 9))
        cnt.pack(side='right', padx=(0, 14))
        SW.Button(head, text='×', bg=HEAD, fg=DIM, relief='flat', bd=0, cursor='hand2',
                  font=('Microsoft YaHei', 12), command=dlg.destroy).pack(side='right', padx=6)
        mode_btn = SW.Button(head, text='专业模式', bg=PANEL, fg=FG, relief='flat', bd=0,
                             font=('Microsoft YaHei', 9), cursor='hand2',
                             activebackground=HEAD, padx=10, pady=(2), command=lambda: toggle_mode())
        mode_btn.pack(side='right', padx=6, pady=10)

        tools = SW.Frame(dlg, bg=PANEL)
        tools.pack(fill='x')
        SW.Button(tools, text='导出 CSV', bg=BTN, fg=BTN_FG, relief='flat', bd=0, cursor='hand2',
                  font=('Microsoft YaHei', 9), command=lambda: export_csv(), padx=12,
                  pady=(3), activebackground='#30363d').pack(side='left', padx=(14, 6), pady=8)
        SW.Button(tools, text='按镜头顺序复制素材', bg=BTN, fg=BTN_FG, relief='flat', bd=0,
                  cursor='hand2', font=('Microsoft YaHei', 9), command=lambda: copy_ordered(),
                  padx=12, pady=(3), activebackground='#30363d').pack(side='left', padx=6, pady=8)
        hint = SW.Label(tools, text='点「拖素材」选素材；缩略图点一下放大', bg=PANEL, fg=DIM,
                        font=('Microsoft YaHei', 8))
        hint.pack(side='left', padx=12)

        body = SW.Frame(dlg, bg=BG)
        body.pack(fill='both', expand=True)
        cv = SW.Canvas(body, bg=BG, highlightthickness=0)
        sb = SW.Scrollbar(body, command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        cv.pack(side='left', fill='both', expand=True)
        inner = SW.Frame(cv, bg=BG)
        _win = cv.create_window((0, 0), window=inner, anchor='nw')
        inner.bind('<Configure>', lambda e: cv.configure(scrollregion=cv.bbox('all')))
        cv.bind('<Configure>', lambda e: cv.itemconfig(_win, width=e.width))

        def bind_wheel(w):
            w.bind('<MouseWheel>', lambda e: (cv.yview_scroll(int(-e.delta / 120), 'units'), 'break')[-1])
            for c in w.winfo_children():
                bind_wheel(c)

        def head_row():
            if not st['pro']:
                return
            bar = SW.Frame(inner, bg='#12171e')
            bar.pack(fill='x', padx=14, pady=(6, 2))
            for txt_, wd in (('镜号', 6), ('画面描述', 30), ('状态', 8), ('备注', 24),
                             ('机位（类型 · 相机 · 运镜 · 素材）', 40)):
                SW.Label(bar, text=txt_, bg='#12171e', fg=DIM, font=('Microsoft YaHei', 8),
                         width=wd, anchor='w').pack(side='left', padx=(0, 6))

        def save():
            self._shots_save(project, st['rows'])

        def preview(mid):
            m = self._shot_meta(mid)
            if not m or not m['path'] or not os.path.exists(m['path']):
                return
            pv = SW.Toplevel(dlg)
            pv.title(m['name'])
            sw2, sh2 = pv.winfo_screenwidth(), pv.winfo_screenheight()
            W2, H2 = min(z(1000), sw2 - z(120)), min(z(720), sh2 - z(120))
            pv.geometry('%dx%d+%d+%d' % (W2, H2, (sw2 - W2) // 2, (sh2 - H2) // 2))
            pv.configure(bg='black')
            self.popup(pv)
            try:
                from PIL import Image as _I
                with _I.open(m['path']) as im:
                    im = im.convert('RGB')
                    im.thumbnail((W2 - z(24), H2 - z(60)))
                    ph = ImageTk.PhotoImage(im)
            except Exception:
                ph = None
            st['imgs'].append(ph)
            lb = tk.Label(pv, image=ph, bg='black') if ph else SW.Label(pv, text='预览失败', bg='black', fg=DIM)
            lb.pack(expand=True)
            SW.Label(pv, text='%s   %s' % (m['name'], m['meta']), bg='black', fg=BTN_FG,
                     font=('Microsoft YaHei', 9)).pack(pady=8)
            pv.bind('<Escape>', lambda e: pv.destroy())
            pv.bind('<Button-1>', lambda e: pv.destroy())

        def slot_widget(parent, cam, row, w=300):
            box = SW.Frame(parent, bg=PANEL, width=(w), height=(54))
            box.pack_propagate(False)
            box.grid_propagate(False)
            mats = cam.get('mats') or []
            first = self._shot_meta(mats[0]) if mats else None
            ph = self._shot_photo(mats[0], z(96)) if mats else None
            if ph:
                st['imgs'].append(ph)

            def pick():
                def got(mid):
                    cam.setdefault('mats', []).append(mid)
                    save()
                    render()
                self._shots_pick(project, got, parent=dlg)

            def menu(ev):
                mu = tk.Menu(box, tearoff=0, bg=HEAD, fg=BTN_FG, activebackground=ACCENT)
                mu.add_command(label='加一个素材…', command=pick)
                if mats:
                    mu.add_command(label='看大图…', command=lambda: preview(mats[0]))
                    mu.add_command(label='清空这格', command=lambda: (cam.pop('mats', None), save(), render()))
                mu.tk_popup(ev.x_root, ev.y_root)

            if first:
                txt = '%s\n%s' % (first['name'][:24], first['meta'])
                if len(mats) > 1:
                    txt = '＋%d  %s\n%s' % (len(mats) - 1, first['name'][:20], first['meta'])
                b = SW.Button(box, text=txt, image=ph, compound='left', bg='#21262d', fg=FG,
                              relief='flat', bd=0, anchor='w', font=('Microsoft YaHei', 8),
                              cursor='hand2', activebackground=HEAD,
                              command=lambda: preview(mats[0]))
                b.pack(fill='x')
                b.bind('<Button-3>', menu)
            else:
                b = SW.Button(box, text='拖素材', bg='#21262d', fg=DIM, relief='flat', bd=0,
                              font=('Microsoft YaHei', 9), cursor='hand2',
                              activebackground=HEAD, command=pick, height=(2))
                b.pack(fill='x')
                b.bind('<Button-3>', menu)
            return box

        def chip_btn(parent, cam, key, values, fallback, col):
            val = cam.get(key) or fallback
            def cyc():
                try:
                    i = values.index(val)
                except ValueError:
                    i = -1
                nv = '' if i + 1 >= len(values) else values[i + 1]
                cam[key] = nv
                save()
                render()
            b = SW.Button(parent, text=val, bg='#21262d', fg=col, relief='flat', bd=0,
                          font=('Microsoft YaHei', 8), cursor='hand2', padx=8, pady=(1),
                          activebackground=HEAD, command=cyc)
            return b

        def render():
            for c in inner.winfo_children():
                c.destroy()
            st['imgs'] = []
            n_all = sum(max(1, len(r.get('cams') or [{}])) for r in st['rows'])
            n_ok = 0
            for r in st['rows']:
                for cm_ in (r.get('cams') or [{}]):
                    if cm_.get('mats'):
                        n_ok += 1
            if st['pro']:
                cnt.config(text='%d 个镜头 · %d 条机位 · 已配 %d' % (len(st['rows']), n_all, n_ok))
            else:
                cnt.config(text='%d 个镜头 · 已配 %d' % (len(st['rows']), n_ok))

            if st['pro']:
                hd = SW.Frame(inner, bg='#12171e')
                hd.pack(fill='x', padx=14, pady=(8, 2))
                for i, (t_, wd) in enumerate((('镜号', 44), ('画面描述', 210), ('状态', 64),
                                              ('备注', 170), ('机位（类型 · 相机 · 运镜 · 素材）', 420))):
                    hd.columnconfigure(i, minsize=(wd))
                    SW.Label(hd, text=t_, bg='#12171e', fg=DIM,
                             font=('Microsoft YaHei', 8)).grid(row=0, column=i, sticky='w',
                                                              padx=(0, 8), pady=6)

            def row_btns(parent, ri):
                fr = SW.Frame(parent, bg=PANEL)
                for lbl, cb in (('删', lambda i=ri: del_row(i)),
                                ('↓', lambda i=ri: move_row(i, 1)),
                                ('↑', lambda i=ri: move_row(i, -1))):
                    SW.Button(fr, text=lbl, bg=PANEL, fg=DIM, relief='flat', bd=0, cursor='hand2',
                              font=('Microsoft YaHei', 9), width=(2), command=cb,
                              activebackground=HEAD).pack(side='right', padx=1)
                return fr

            for ri, r in enumerate(st['rows']):
                cams = r.get('cams') or [{}]
                r['cams'] = cams
                card = SW.Frame(inner, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
                card.pack(fill='x', padx=14, pady=4)
                if not st['pro']:
                    card.columnconfigure(0, weight=1)
                else:
                    card.columnconfigure(4, weight=1)
                stt_col = {'已拍': '#3fb950', '待补': '#d29922', '未拍': DIM, '废': '#f85149'}

                if st['pro']:
                    e_seq = SW.Entry(card, bg=PANEL, fg=DIM, insertbackground=FG, relief='flat',
                                     font=('Microsoft YaHei', 10), width=4, justify='center')
                    e_seq.insert(0, r.get('seq', ''))
                    e_seq.grid(row=0, column=0, padx=(12, 6), pady=(10, 4), sticky='w')
                    e_seq.bind('<FocusOut>', lambda e, rr=r, w=e_seq: (rr.__setitem__('seq', w.get().strip()), save()))
                    e_desc = SW.Entry(card, bg=PANEL, fg=FG, insertbackground=FG, relief='flat',
                                      font=('Microsoft YaHei', 11), width=26)
                    e_desc.insert(0, r.get('desc', ''))
                    e_desc.grid(row=0, column=1, sticky='w', padx=(0, 8), pady=(10, 4))
                    e_desc.bind('<FocusOut>', lambda e, rr=r, w=e_desc: (rr.__setitem__('desc', w.get().strip()), save()))
                    stt = r.get('status', '待补')
                    SW.Button(card, text=stt, bg='#21262d', fg=stt_col.get(stt, DIM), relief='flat',
                              bd=0, font=('Microsoft YaHei', 8), cursor='hand2', padx=10, pady=(1),
                              activebackground=HEAD,
                              command=lambda rr=r: (rr.__setitem__('status', self.SHOT_ST[(self.SHOT_ST.index(rr.get('status', '待补')) + 1) % len(self.SHOT_ST)] if rr.get('status', '待补') in self.SHOT_ST else 0), save(), render())
                              ).grid(row=0, column=2, sticky='w', padx=(0, 8), pady=(10, 4))
                    e_note = SW.Entry(card, bg=PANEL, fg=DIM, insertbackground=FG, relief='flat',
                                      font=('Microsoft YaHei', 9), width=18)
                    e_note.insert(0, r.get('note', ''))
                    e_note.grid(row=0, column=3, sticky='w', pady=(10, 4))
                    e_note.bind('<FocusOut>', lambda e, rr=r, w=e_note: (rr.__setitem__('note', w.get().strip()), save()))
                    row_btns(card, ri).grid(row=0, column=5, sticky='ne', padx=(6, 10), pady=8)

                    for ci, cm in enumerate(cams):
                        cl = SW.Frame(card, bg=PANEL)
                        cl.grid(row=1 + ci, column=0, columnspan=6, sticky='ew', padx=(14, 10), pady=(0, 4))
                        cl.columnconfigure(4, weight=1)
                        SW.Label(cl, text='|', bg=PANEL, fg=LINE, width=(1)).grid(row=0, column=0, sticky='ns')
                        chip_btn(cl, cm, 'ab', ['A', 'B', ''], 'A',
                                 '#f0883e' if cm.get('ab') == 'B' else '#388bfd').grid(row=0, column=1, padx=(4, 4))
                        for key, wd in (('cam', 9), ('move', 6)):
                            e = SW.Entry(cl, bg='#21262d', fg=BTN_FG, insertbackground=FG, relief='flat',
                                         font=('Microsoft YaHei', 8), width=wd)
                            e.insert(0, cm.get(key, ''))
                            e.grid(row=0, column=(2 if key == 'cam' else 3), padx=3)
                            e.bind('<FocusOut>', lambda e, cc=cm, k=key, w=e: (cc.__setitem__(k, w.get().strip()), save()))
                        slot_widget(cl, cm, r, w=280).grid(row=0, column=4, sticky='w', padx=(6, 4))
                        SW.Button(cl, text='＋', bg=PANEL, fg=DIM, relief='flat', bd=0, cursor='hand2',
                                  font=('Microsoft YaHei', 9), width=(2),
                                  command=lambda rr=r: (rr['cams'].append({}), save(), render())
                                  ).grid(row=0, column=5, padx=1)
                        if len(cams) > 1:
                            SW.Button(cl, text='−', bg=PANEL, fg=DIM, relief='flat', bd=0, cursor='hand2',
                                      font=('Microsoft YaHei', 9), width=(2),
                                      command=lambda rr=r, i=ci: (rr['cams'].pop(i), save(), render())
                                      ).grid(row=0, column=6, padx=1)
                    addcam = SW.Label(card, text='＋ 加一条机位', bg=PANEL, fg=DIM,
                                      font=('Microsoft YaHei', 8), cursor='hand2')
                    addcam.grid(row=1 + len(cams), column=0, columnspan=6, sticky='w', padx=26, pady=(0, 8))
                    addcam.bind('<Button-1>', lambda e, rr=r: (rr['cams'].append({}), save(), render()))
                else:
                    e_desc = SW.Entry(card, bg=HEAD, fg=FG, insertbackground=FG, relief='flat',
                                      font=('Microsoft YaHei', 12), width=24,
                                      highlightthickness=1, highlightbackground=LINE,
                                      highlightcolor='#388bfd')
                    e_desc.insert(0, r.get('desc', ''))
                    e_desc.grid(row=0, column=0, sticky='ew', padx=(12, 8), pady=(10, 6))
                    e_desc.bind('<FocusOut>', lambda e, rr=r, w=e_desc: (rr.__setitem__('desc', w.get().strip()), save()))
                    row_btns(card, ri).grid(row=0, column=1, sticky='ne', padx=(2, 10), pady=8)
                    slot_widget(card, cams[0], r, w=300).grid(row=1, column=0, columnspan=2,
                                                              sticky='w', padx=12, pady=(0, 12))

            SW.Button(inner, text='＋ 加一个镜头', bg=PANEL, fg=FG, relief='flat', bd=0,
                      cursor='hand2', font=('Microsoft YaHei', 9), command=add_row,
                      padx=14, pady=(4)).pack(anchor='w', padx=14, pady=(6, 14))
            bind_wheel(inner)

        def add_row():
            st['rows'].append({'seq': '%02d' % (len(st['rows']) + 1), 'desc': '', 'status': '待补',
                               'note': '', 'cams': [{}]})
            save()
            render()

        def del_row(i):
            if len(st['rows']) <= 1:
                st['rows'][0] = {'seq': '01', 'desc': '', 'status': '待补', 'note': '', 'cams': [{}]}
            else:
                st['rows'].pop(i)
            save()
            render()

        def move_row(i, d):
            j = i + d
            if 0 <= j < len(st['rows']):
                st['rows'][i], st['rows'][j] = st['rows'][j], st['rows'][i]
                save()
                render()

        def toggle_mode():
            st['pro'] = not st['pro']
            mode_btn.config(text='专业模式 开' if st['pro'] else '专业模式',
                            bg='#173056' if st['pro'] else PANEL,
                            fg='#388bfd' if st['pro'] else FG)
            render()

        def export_csv():
            path = filedialog.asksaveasfilename(parent=dlg, title='导出剪辑清单 CSV',
                                                defaultextension='.csv',
                                                initialfile='剪辑清单_%s.csv' % project,
                                                filetypes=[('CSV', '*.csv')])
            if not path:
                return
            try:
                import csv
                with open(path, 'w', encoding='utf-8-sig', newline='') as fp:
                    w_ = csv.writer(fp)
                    w_.writerow(['镜号', '画面描述', '机位', '相机', '运镜', '状态', '备注', '素材'])
                    for r in st['rows']:
                        for cm in (r.get('cams') or [{}]):
                            names = ' | '.join((self._shot_meta(m) or {}).get('name', '') for m in (cm.get('mats') or []))
                            w_.writerow([r.get('seq', ''), r.get('desc', ''), cm.get('ab', ''),
                                         cm.get('cam', ''), cm.get('move', ''), r.get('status', ''),
                                         r.get('note', ''), names])
                messagebox.showinfo('剪辑清单', '导出好了：\n%s' % path, parent=dlg)
            except Exception as e:
                messagebox.showerror('剪辑清单', '导出失败：%s' % e, parent=dlg)

        def copy_ordered():
            dst = filedialog.askdirectory(parent=dlg, title='选一个空文件夹放按序排好的素材')
            if not dst:
                return
            done, miss, used = 0, 0, set()
            for r in st['rows']:
                for cm in (r.get('cams') or [{}]):
                    for k, mid in enumerate(cm.get('mats') or []):
                        m = self._shot_meta(mid)
                        if not m or not os.path.exists(m['path']):
                            miss += 1
                            continue
                        pre = re.sub(r'[\/:*?"<>|]', '_', (r.get('seq') or 'x').strip()) or 'x'
                        if k:
                            pre += chr(ord('a') + k - 1)
                        fn = '%s_%s' % (pre, os.path.basename(m['path']))
                        tgt = os.path.join(dst, fn)
                        base, ext = os.path.splitext(tgt)
                        n = 2
                        while tgt.lower() in used or os.path.exists(tgt):
                            tgt = '%s_%d%s' % (base, n, ext)
                            n += 1
                        try:
                            shutil.copy2(m['path'], tgt)
                            used.add(tgt.lower())
                            done += 1
                        except Exception:
                            miss += 1
            messagebox.showinfo('剪辑清单', '复制完成：%d 个文件%s' % (
                done, ('，%d 个没能复制' % miss) if miss else ''), parent=dlg)

        dlg.bind('<Escape>', lambda e: (save(), dlg.destroy()))
        render()


    def on_close(self):
        self._save_geo()
        try:
            self.audio.close()
        except Exception:
            pass
        kill_children()
        try:
            self.con.close()
        except Exception:
            pass
        self.root.destroy()


if __name__ == '__main__':
    enable_dpi_awareness()
    log('=== start v%s pid=%d ffmpeg=%s ===' % (VERSION, os.getpid(), FF))
    try:
        r = tk.Tk()
        App(r)
        if '--topmost' in sys.argv:
            r.attributes('-topmost', True)
        r.mainloop()
    except Exception:
        log('FATAL ' + traceback.format_exc())
        try:
            messagebox.showerror('台风素材库启动失败', traceback.format_exc()[-800:])
        except Exception:
            pass
