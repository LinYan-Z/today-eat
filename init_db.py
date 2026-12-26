# -*- coding: utf-8 -*-
"""
============================================================
 今天吃点啥 —— 数据库初始化脚本
============================================================
功能：
  1. 创建 6 张数据表（users / canteens / dishes / meal_logs / reviews / favorites）
  2. 写入示例数据：食堂窗口、菜品、用户、历史用餐记录、评论

运行方式：
    python init_db.py
说明：
  该脚本会【先删除、再重建】数据库，所以运行后所有数据恢复到初始示例状态。
  真实菜品图片和价格替换时，请修改下方 DISHES 列表，或直接在 SQLite 中改 dishes 表。
============================================================
"""
import os
import sqlite3
import random
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'today_eat.db')

# ---------------------------------------------------------
# 一、表结构定义（含主键、外键、约束，符合数据库规范化要求）
# ---------------------------------------------------------
SCHEMA = """
PRAGMA foreign_keys = ON;

-- 1. 用户表
CREATE TABLE IF NOT EXISTS users (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    username     TEXT    NOT NULL UNIQUE,              -- 登录账号
    password_hash TEXT   NOT NULL,                     -- 密码哈希（不明文存储）
    nickname     TEXT    NOT NULL,                     -- 昵称
    avatar_color TEXT    NOT NULL DEFAULT '#FF7A45',   -- 头像底色
    role         TEXT    NOT NULL DEFAULT 'user',      -- 角色：user 普通用户 / admin 管理员
    created_at   TEXT    NOT NULL                      -- 注册时间
);

-- 2. 食堂 / 窗口表
CREATE TABLE IF NOT EXISTS canteens (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,                          -- 窗口名称
    location    TEXT NOT NULL,                          -- 所在食堂楼
    floor       TEXT NOT NULL DEFAULT '1F',             -- 楼层
    description TEXT DEFAULT ''                         -- 简介
);

-- 3. 菜品表（核心业务表）
CREATE TABLE IF NOT EXISTS dishes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,                       -- 菜品名称
    price       REAL    NOT NULL,                       -- 价格（元）
    canteen_id  INTEGER NOT NULL,                       -- 所属窗口（外键）
    image_url   TEXT    DEFAULT '',                     -- 图片路径，留空则前端显示占位图
    emoji       TEXT    NOT NULL DEFAULT '🍚',          -- 无图时的占位图标
    tags        TEXT    DEFAULT '',                     -- 口味标签，逗号分隔（辣/清淡/素食...）
    category    TEXT    NOT NULL DEFAULT '中餐',         -- 餐品分类：中餐/快餐/饮品/甜品/小吃/素食
    meal_types  TEXT    DEFAULT '早,午,晚',              -- 适合餐次，逗号分隔
    calories    INTEGER DEFAULT 0,                      -- 估算热量（千卡）
    description TEXT    DEFAULT '',                     -- 菜品描述
    created_at  TEXT    NOT NULL,
    FOREIGN KEY (canteen_id) REFERENCES canteens(id) ON DELETE CASCADE
);

-- 4. 用餐记录表（月账单的数据来源）
CREATE TABLE IF NOT EXISTS meal_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,                        -- 谁吃的（外键）
    dish_id    INTEGER NOT NULL,                        -- 吃了什么（外键）
    meal_type  TEXT    NOT NULL,                        -- 早餐 / 午餐 / 晚餐 / 夜宵
    price      REAL    NOT NULL,                        -- 当次实际花费（冗余保存，防止菜品调价影响历史账单）
    eaten_at   TEXT    NOT NULL,                        -- 用餐日期时间
    note       TEXT    DEFAULT '',                      -- 备注
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (dish_id) REFERENCES dishes(id) ON DELETE CASCADE
);

-- 5. 评论 / 评分表（避雷功能）
CREATE TABLE IF NOT EXISTS reviews (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id   INTEGER NOT NULL,
    dish_id   INTEGER NOT NULL,
    rating    INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),  -- 1~5 星
    content   TEXT DEFAULT '',
    is_avoid  INTEGER NOT NULL DEFAULT 0,               -- 是否标记为「踩雷」
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (dish_id) REFERENCES dishes(id) ON DELETE CASCADE
);

-- 6. 收藏表
CREATE TABLE IF NOT EXISTS favorites (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id   INTEGER NOT NULL,
    dish_id   INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (dish_id) REFERENCES dishes(id) ON DELETE CASCADE,
    UNIQUE (user_id, dish_id)                            -- 同一菜品不可重复收藏
);

-- 提升查询性能的索引
CREATE INDEX IF NOT EXISTS idx_meal_logs_user_date ON meal_logs(user_id, eaten_at);
CREATE INDEX IF NOT EXISTS idx_reviews_dish ON reviews(dish_id);
CREATE INDEX IF NOT EXISTS idx_favorites_user ON favorites(user_id);
"""

# ---------------------------------------------------------
# 二、示例数据：食堂窗口
# 真实使用时请替换为本校实际窗口
# ---------------------------------------------------------
CANTEENS = [
    # 本校食堂：2F 汇百味、3F 北山苑（窗口名来自学校官方推文 + 美团信息）
    # ★ 注意：下方 DISHES 的第 3 列「窗口序号」与本列表顺序一一对应，勿随意调整顺序
    # ============ 北山苑美食餐厅（食堂三层）============
    ('滑蛋饭', '北山苑', '3F', '招牌滑蛋饭系列，现点现做，月售600+'),
    # ============ 汇百味休闲餐厅（食堂二层）============
    ('沈大爷拌饭', '汇百味', '2F', '拌饭专门店，月售1000+，回头客超多'),
    # ============ 北山苑美食餐厅（食堂三层·续）============
    ('张家川兰州拉面', '北山苑', '3F', '现拉现煮，汤清面劲，官方推文推荐窗口'),
    ('石锅饭', '北山苑', '3F', '石锅拌饭/石锅鸡蛋面，锅气十足'),
    ('小炒公社', '北山苑', '3F', '现点现炒小炒盖饭，锅气家常味'),
    ('黄焖鸡米饭', '北山苑', '3F', '酱香浓郁，鸡肉土豆金针菇荤素搭配'),
    ('香灶干锅', '北山苑', '3F', '干锅鸡/虾/排骨，麻辣过瘾越吃越上头'),
    ('烧腊烧鸭饭', '北山苑', '3F', '广式烧腊，皮脆肉嫩多汁'),
    ('禾也轻食', '北山苑', '3F', '轻食沙拉低卡餐，健身党福音'),
    ('砂锅焗拌饭', '北山苑', '3F', '砂锅焗饭系列，啫啫煲滋滋作响'),
    ('香灶火锅冒菜', '北山苑', '3F', '火锅味冒菜，麻辣鲜香，「食堂显眼包」'),
    ('炸鸡汉堡', '北山苑', '3F', '炸鸡汉堡小吃，解馋一绝'),
    ('粉面世家', '北山苑', '3F', '羊肉粉/螺蛳粉/米线/炒河粉，花样粉面'),
    # ============ 汇百味休闲餐厅（食堂二层·续）============
    ('自选快餐', '汇百味', '2F', '两荤一素/三荤一素自由搭配，省钱吃饱'),
    ('重庆小面', '汇百味', '2F', '麻辣鲜香，豌杂/牛肉/肥肠小面'),
    ('煎饼侠', '汇百味', '2F', '杂粮煎饼一切皆可卷，早八救星'),
    ('亦鱼亦饭', '汇百味', '2F', '烤鱼饭/鱼片饭，无骨无刺配米饭'),
    ('肥肠鸡', '汇百味', '2F', '肥肠滑嫩鸡肉鲜美，食堂人气招牌'),
    ('五谷鱼粉', '汇百味', '2F', '鱼粉汤底浓郁，酸辣番茄任选'),
    ('粥铺', '汇百味', '2F', '营养粥+蒸饺烧麦，早餐暖胃首选'),
    ('惠芯意鲜饺坊', '汇百味', '2F', '手工现包水饺，皮薄馅大'),
    ('铁板厨房', '汇百味', '2F', '铁板炒饭/铁板意面，滋滋作响端上桌'),
    ('鸡排饭', '汇百味', '2F', '现炸大鸡排，外酥里嫩咔嚓响'),
]

# ---------------------------------------------------------
# 三、示例数据：菜品
# 元组顺序：(菜名, 价格, 窗口序号, emoji, 标签, 适合餐次, 热量, 描述)
# ★ 拿到本校真实价格后，直接改这里的 name / price 即可
# ---------------------------------------------------------
DISHES = [
    # ============ 汇百味 2F · 沈大爷拌饭（价格取自真实菜单） ============
    ('瓦香鸡拌饭', 14.0, 2, '🍗', '微辣,招牌,下饭', '午,晚', 750, '新品招牌，门店销量第1，月售200+'),
    ('番茄鸡蛋拌饭', 11.2, 2, '🍅', '清淡,素菜,便宜', '午,晚', 520, '酸甜开胃，月售100+，回头客推荐'),
    ('肉酱土豆泥拌饭', 11.2, 2, '🥔', '荤菜,下饭,便宜', '午,晚', 600, '门店销量第2，肉酱给得足'),
    ('风味土豆烧牛肉拌饭', 16.5, 2, '🥘', '荤菜,下饭,招牌', '午,晚', 780, '土豆烧牛肉，咸口入味'),

    # ============ 北山苑 3F · 滑蛋饭（价格取自真实菜单） ============
    ('香菇鸡滑蛋饭', 14.0, 1, '🍗', '清淡,招牌,滑蛋', '午,晚', 680, '门店销量第1，月售100+，鸡肉滑嫩'),
    ('黑椒肉柳滑蛋饭', 14.0, 1, '🥩', '黑椒,荤菜,招牌', '午,晚', 700, '门店销量第2，月售100+，黑椒浓郁'),
    ('青菜牛肉滑蛋饭', 18.0, 1, '🥬', '清淡,高蛋白,滑蛋', '午,晚', 620, '门店销量第3，月售94，牛肉实在'),
    ('孜然肉片滑蛋饭', 15.0, 1, '🍖', '孜然,荤菜,下饭', '午,晚', 680, '约125克，孜然香味足'),
    ('双椒回锅肉滑蛋饭', 14.0, 1, '🌶️', '微辣,荤菜,下饭', '午,晚', 720, '约125克，微辣猪肉，川味回锅'),
    ('双椒肉丝滑蛋饭', 14.0, 1, '🌶️', '微辣,荤菜,滑蛋', '午,晚', 650, '约125克，月售41，下饭神器'),
    ('泡椒鱼片滑蛋饭', 14.0, 1, '🐟', '微辣,荤菜,滑蛋', '午,晚', 560, '泡椒味鱼片，约125克，酸辣开胃'),
    ('鱼香肉丝', 14.0, 1, '🥘', '微辣,招牌,下饭', '午,晚', 640, '约125克，鱼香猪肉蒜香，川菜经典'),
    ('韭菜肉丝滑蛋饭', 14.0, 1, '🥬', '咸香,荤菜,滑蛋', '午,晚', 600, '经典家常味，韭菜香气足'),

    # ============ 北山苑 3F · 早餐（通用基础款） ============
    ('茶叶蛋', 2.0, 1, '🥚', '便宜,早餐,高蛋白', '早', 80, '加餐神器'),
    ('肉包', 2.5, 1, '🥟', '早餐,经典,便宜', '早', 260, '现蒸肉包，皮薄馅足'),
    ('豆浆', 2.0, 1, '🥛', '早餐,便宜,经典', '早', 120, '现磨豆浆，暖胃'),

    # ============ 北山苑 3F · 张家川兰州拉面（官方推文推荐） ============
    ('牛肉拉面', 12.0, 3, '🍜', '汤面,牛,招牌', '早,午,晚', 550, '现拉现煮，一清二白三红四绿，汤头浓郁'),
    ('牛肉拌面', 13.0, 3, '🍜', '干拌,牛,面', '午,晚', 640, '面条劲道，酱香入味'),
    ('素拉面', 9.0, 3, '🥬', '清淡,素,便宜', '早,午,晚', 420, '素面实惠，配青菜荷包蛋'),
    ('羊肉烩面', 14.0, 3, '🐑', '汤面,暖胃,羊', '午,晚', 620, '羊汤醇厚，冬天来一碗回暖'),

    # ============ 北山苑 3F · 石锅饭 ============
    ('石锅拌饭', 14.0, 4, '🥘', '锅巴,招牌,拌饭', '午,晚', 680, '石锅滋滋作响，锅巴香脆'),
    ('石锅肥牛拌饭', 16.0, 4, '🥩', '肥牛,招牌,拌饭', '午,晚', 750, '肥牛卷给得足，配韩式辣酱'),
    ('石锅鸡蛋面', 12.0, 4, '🍜', '面,锅巴,特色', '午,晚', 580, '官方推文推荐，面条吸满汤汁'),
    ('石锅豆腐煲', 13.0, 4, '🍲', '豆腐,微辣,煲', '午,晚', 520, '嫩豆腐入石锅，下饭神器'),

    # ============ 北山苑 3F · 小炒公社 ============
    ('辣椒炒肉饭', 13.0, 5, '🌶️', '微辣,荤菜,下饭', '午,晚', 680, '湖南家常味，辣椒炒肉拌饭一绝'),
    ('小炒黄牛肉饭', 15.0, 5, '🥩', '微辣,牛,下饭', '午,晚', 700, '牛肉嫩滑，香辣入味'),
    ('农家一碗香饭', 14.0, 5, '🍳', '荤菜,下饭,蛋', '午,晚', 720, '鸡蛋五花肉同炒，锅气十足'),
    ('青椒肉丝饭', 12.0, 5, '🫑', '咸香,荤菜,便宜', '午,晚', 620, '经典家常青椒肉丝，稳稳的好吃'),

    # ============ 北山苑 3F · 黄焖鸡米饭 ============
    ('黄焖鸡米饭', 13.0, 6, '🍗', '微辣,招牌,下饭', '午,晚', 720, '鸡肉土豆金针菇，酱汁拌饭一绝'),
    ('黄焖鸡加金针菇', 14.0, 6, '🍄', '微辣,加料,下饭', '午,晚', 700, '吸饱汤汁的金针菇最好吃'),
    ('黄焖鸡加土豆', 14.0, 6, '🥔', '微辣,加料,下饭', '午,晚', 740, '土豆绵软入味，越吃越香'),
    ('不辣黄焖鸡米饭', 13.0, 6, '🍗', '不辣,清淡,下饭', '午,晚', 700, '不能吃辣星人的选择'),

    # ============ 北山苑 3F · 香灶干锅 ============
    ('香辣干锅鸡', 15.0, 7, '🍗', '辣,招牌,干锅', '午,晚', 780, '麻辣过瘾，配藕片土豆打底'),
    ('香辣干锅虾', 18.0, 7, '🦐', '辣,虾,干锅', '午,晚', 700, '大虾开背去线，香辣入味'),
    ('干锅排骨', 18.0, 7, '🍖', '辣,排骨,干锅', '午,晚', 820, '排骨炸香再焖，肉香骨酥'),
    ('干锅土豆片', 12.0, 7, '🥔', '素,微辣,便宜', '午,晚', 560, '土豆片焦香，素菜也下饭'),

    # ============ 北山苑 3F · 烧腊烧鸭饭 ============
    ('烧鸭饭', 14.0, 8, '🦆', '烧腊,招牌,荤菜', '午,晚', 720, '皮脆肉嫩多汁，配酸梅酱'),
    ('烧鸭腿饭', 15.0, 8, '🦆', '烧腊,大份,荤菜', '午,晚', 780, '整只鸭腿，肉食爱好者闭眼冲'),
    ('蜜汁叉烧饭', 15.0, 8, '🍖', '烧腊,甜口,荤菜', '午,晚', 760, '叉烧肥瘦相间，蜜香浓郁'),
    ('烧腊双拼饭', 16.0, 8, '🍱', '烧腊,双拼,大份', '午,晚', 820, '烧鸭+叉烧双拼，一次吃两种'),

    # ============ 北山苑 3F · 禾也轻食 ============
    ('鸡胸肉蔬菜沙拉', 12.0, 9, '🥗', '轻食,低卡,健身', '午,晚', 350, '水煮鸡胸+时蔬，油醋汁解腻'),
    ('低卡牛肉轻食碗', 15.0, 9, '🥩', '轻食,牛,高蛋白', '午,晚', 450, '卤牛肉片配糙米饭和蔬菜'),
    ('全麦鸡排三明治', 10.0, 9, '🥪', '轻食,饱腹,方便', '早,午,晚', 420, '非油炸鸡排，饱腹不怕胖'),
    ('藜麦鸡胸便当', 14.0, 9, '🍱', '轻食,低卡,健身', '午,晚', 480, '粗细搭配，减脂期主力餐'),

    # ============ 北山苑 3F · 砂锅焗拌饭 ============
    ('砂锅焗饭', 13.0, 10, '🍚', '锅巴,煲,下饭', '午,晚', 680, '砂锅焗出金黄锅巴，腊味飘香'),
    ('砂锅焗肥牛饭', 15.0, 10, '🥩', '肥牛,煲,下饭', '午,晚', 740, '肥牛洋葱同焗，酱香浓郁'),
    ('砂锅焗排骨饭', 16.0, 10, '🍖', '排骨,煲,大份', '午,晚', 780, '排骨焗得脱骨，米饭吸满肉香'),
    ('砂锅焗鸡丁饭', 13.0, 10, '🍗', '鸡,煲,下饭', '午,晚', 680, '鸡丁嫩滑，砂锅保温到位'),

    # ============ 北山苑 3F · 香灶火锅冒菜（官方推文「食堂显眼包」） ============
    ('三鲜冒菜', 11.0, 11, '🍲', '不辣,汤,冒菜', '午,晚', 520, '骨汤打底，荤素搭配吃不辣'),
    ('微辣冒菜', 12.0, 11, '🍲', '微辣,冒菜,下饭', '午,晚', 560, '微辣刚刚好，配米饭绝了'),
    ('麻辣冒菜', 13.0, 11, '🌶️', '辣,冒菜,招牌', '午,晚', 600, '牛油麻辣锅底，越吃越上头'),
    ('藤椒冒菜', 14.0, 11, '🌿', '藤椒,微麻,冒菜', '午,晚', 580, '藤椒清香麻味，解腻开胃'),

    # ============ 北山苑 3F · 炸鸡汉堡 ============
    ('香辣鸡腿堡', 10.0, 12, '🍔', '快餐,辣,解馋', '午,晚,夜宵', 550, '鸡腿肉现炸，外酥里嫩'),
    ('炸鸡翅一对', 8.0, 12, '🍗', '小吃,解馋,荤菜', '午,晚,夜宵', 320, '咔嚓一声，肉汁四溢'),
    ('鸡米花', 7.0, 12, '🍗', '小吃,解馋,便宜', '午,晚,夜宵', 300, '追剧标配，一口一个'),
    ('薯条', 6.0, 12, '🍟', '小吃,素,便宜', '午,晚,夜宵', 280, '现炸薯条，撒盐刚好'),
    ('冰可乐', 4.0, 12, '🥤', '饮料,解腻,冰', '午,晚,夜宵', 140, '肥宅快乐水，配炸鸡更快乐'),

    # ============ 北山苑 3F · 粉面世家 ============
    ('合川羊肉粉', 12.0, 13, '🍜', '粉,羊,招牌', '午,晚', 600, '官方推文推荐，羊肉汤鲜粉滑'),
    ('招牌螺蛳粉', 12.0, 13, '🍜', '粉,酸辣,招牌', '午,晚', 620, '酸笋够味腐竹脆香，加炸蛋灵魂到位'),
    ('螺蛳粉加炸蛋', 14.0, 13, '🥚', '粉,酸辣,加料', '午,晚', 700, '炸蛋吸满汤汁，嗦粉的快乐'),
    ('四鲜米线', 11.0, 13, '🍲', '米线,清淡,汤', '午,晚', 540, '官方推文同款，鲜美清爽'),
    ('炒河粉', 11.0, 13, '🍝', '炒粉,锅气,荤菜', '午,晚', 640, '干身不油腻，镬气十足'),
    ('红油抄手', 10.0, 13, '🥟', '辣,抄手,小吃', '午,晚', 520, '皮薄馅大，红油香而不燥'),

    # ============ 汇百味 2F · 自选快餐 ============
    ('自选快餐一荤两素', 10.0, 14, '🍱', '快餐,实惠,自选', '午,晚', 600, '自由搭配，性价比之王'),
    ('自选快餐两荤一素', 12.0, 14, '🍱', '快餐,实惠,自选', '午,晚', 700, '打菜阿姨不手抖，分量足'),
    ('自选快餐三荤一素', 14.0, 14, '🍱', '快餐,大份,自选', '午,晚', 820, '干饭人顶配，吃饱吃好'),

    # ============ 汇百味 2F · 重庆小面 ============
    ('重庆小面(素)', 8.0, 15, '🌶️', '辣,面,便宜', '早,午,晚', 480, '麻辣鲜香，重庆人的早餐'),
    ('豌杂小面', 11.0, 15, '🍜', '辣,面,招牌', '午,晚', 580, '豌豆耙软杂酱香浓，拌开就香'),
    ('牛肉小面', 13.0, 15, '🍜', '辣,牛,面', '午,晚', 620, '牛肉块给得实在，汤辣得过瘾'),
    ('肥肠小面', 14.0, 15, '🍜', '辣,肥肠,面', '午,晚', 660, '肥肠处理得干净，越嚼越香'),

    # ============ 汇百味 2F · 煎饼侠 ============
    ('杂粮煎饼', 7.0, 16, '🥞', '早餐,便宜,饱腹', '早,午', 450, '山东煎饼一切皆可卷'),
    ('加蛋杂粮煎饼', 8.0, 16, '🥞', '早餐,蛋,饱腹', '早,午', 500, '加个蛋更顶饱，早八救星'),
    ('鸡柳煎饼', 10.0, 16, '🥞', '荤菜,饱腹,小吃', '早,午,晚', 560, '现炸鸡柳+薄脆+酱料，管饱'),
    ('手抓饼', 7.0, 16, '🫓', '早餐,酥脆,便宜', '早,午', 480, '千层酥脆，加里脊更香'),

    # ============ 汇百味 2F · 亦鱼亦饭 ============
    ('香辣烤鱼饭', 15.0, 17, '🐟', '辣,鱼,招牌', '午,晚', 680, '无骨无刺，香辣入味配米饭'),
    ('番茄鱼饭', 14.0, 17, '🍅', '酸甜,鱼,不辣', '午,晚', 600, '番茄汤底酸甜开胃，鱼嫩无刺'),
    ('蒜香鱼片饭', 14.0, 17, '🧄', '蒜香,鱼,下饭', '午,晚', 620, '蒜香浓郁，鱼片滑嫩'),
    ('酸菜鱼饭', 15.0, 17, '🐟', '酸辣,鱼,下饭', '午,晚', 640, '酸菜爽口，鱼片嫩滑，汤都拌饭'),

    # ============ 汇百味 2F · 肥肠鸡 ============
    ('招牌肥肠鸡饭', 14.0, 18, '🍗', '微辣,招牌,下饭', '午,晚', 700, '肥肠滑嫩鸡肉鲜美，食堂人气王'),
    ('肥肠鸡拌面', 13.0, 18, '🍜', '微辣,面,拌面', '午,晚', 660, '肥肠鸡汤汁拌面，香到舔盘'),
    ('肥肠鸡单人锅', 18.0, 18, '🍲', '微辣,大份,锅', '午,晚', 850, '小锅慢煨，加饭免费管饱'),

    # ============ 汇百味 2F · 五谷鱼粉 ============
    ('原味鱼粉', 11.0, 19, '🐟', '粉,清淡,鱼', '午,晚', 560, '大骨原汤，鱼肉鲜嫩无刺'),
    ('酸辣鱼粉', 12.0, 19, '🌶️', '粉,酸辣,开胃', '午,晚', 580, '酸辣开胃，嗦粉快乐老家'),
    ('番茄鱼粉', 12.0, 19, '🍅', '粉,酸甜,不辣', '午,晚', 560, '番茄浓汤熬制，酸甜可口'),
    ('麻辣鱼粉', 13.0, 19, '🌶️', '粉,辣,重口', '午,晚', 600, '无辣不欢专属，汤底红亮'),

    # ============ 汇百味 2F · 粥铺 ============
    ('皮蛋瘦肉粥', 6.0, 20, '🥣', '早餐,暖胃,粥', '早,午', 280, '绵密顺滑，经典咸粥'),
    ('南瓜粥', 4.0, 20, '🎃', '早餐,甜,粥', '早', 200, '香甜软糯，暖胃舒坦'),
    ('白粥配咸菜', 3.0, 20, '🥣', '早餐,清淡,便宜', '早', 150, '简单舒服，肠胃休息日'),
    ('鲜肉蒸饺', 6.0, 20, '🥟', '早餐,饺,荤菜', '早,午', 320, '官方推文推荐，多汁鲜美'),
    ('糯米烧麦', 5.0, 20, '🥟', '早餐,糯,饱腹', '早', 300, '糯米油润，胡椒香点睛'),
    ('桂花糕', 5.0, 20, '🍮', '早餐,甜,点心', '早,午', 240, '香甜不腻，饭后小甜蜜'),

    # ============ 汇百味 2F · 惠芯意鲜饺坊 ============
    ('白菜猪肉水饺', 9.0, 21, '🥟', '水饺,清淡,饱腹', '午,晚', 520, '手工现包，皮薄馅大'),
    ('韭菜鸡蛋水饺', 9.0, 21, '🥟', '水饺,素,经典', '午,晚', 480, '韭菜鸡蛋经典搭配，鲜香'),
    ('玉米猪肉水饺', 10.0, 21, '🥟', '水饺,甜口,荤菜', '午,晚', 520, '玉米粒清甜，孩子都爱'),
    ('酸汤水饺', 11.0, 21, '🍲', '水饺,酸辣,汤', '午,晚', 540, '酸汤开胃，饺子蘸汤更香'),

    # ============ 汇百味 2F · 铁板厨房 ============
    ('扬州蛋炒饭', 9.0, 22, '🍳', '炒饭,蛋,便宜', '午,晚', 600, '色泽金黄蛋香扑鼻，官方推文同款'),
    ('扬州炒饭', 12.0, 22, '🍚', '炒饭,料足,招牌', '午,晚', 660, '火腿虾仁青豆，料给得足'),
    ('铁板黑椒牛肉意面', 15.0, 22, '🍝', '意面,牛,西式', '午,晚', 720, '现点现做滋滋响，配溏心蛋'),
    ('番茄鸡肉铁板意面', 14.0, 22, '🍝', '意面,酸甜,不辣', '午,晚', 660, '番茄酱汁浓郁，鸡肉滑嫩'),

    # ============ 汇百味 2F · 鸡排饭 ============
    ('香辣鸡排饭', 12.0, 23, '🍗', '鸡排,辣,招牌', '午,晚', 680, '现炸大鸡排，外酥里嫩不柴'),
    ('大鸡排(单点)', 8.0, 23, '🍗', '鸡排,小吃,解馋', '午,晚,夜宵', 380, '比脸大的鸡排，撒孜然椒盐'),
    ('鸡排双拼饭', 14.0, 23, '🍱', '鸡排,双拼,大份', '午,晚', 760, '鸡排+鸡米花双拼，快乐加倍'),
    ('台式卤肉鸡排饭', 13.0, 23, '🍖', '卤肉,鸡排,下饭', '午,晚', 740, '卤肉臊子香浓，鸡排酥脆'),
]

# ---------------------------------------------------------
# 四、示例用户（密码统一明文 123456，入库前做哈希）
# ---------------------------------------------------------
USERS = [
    ('zhangsan', '123456', '张三', '#FF7A45', 'user'),
    ('lisi', '123456', '李四', '#36CFC9', 'user'),
    ('wangwu', '123456', '王五', '#9254DE', 'user'),
    ('admin', '123456', '管理员', '#597EF7', 'admin'),
]


def create_tables(cur):
    """执行建表脚本"""
    cur.executescript(SCHEMA)


def seed_canteens(cur):
    """写入食堂窗口数据，返回 id 列表"""
    cur.executemany(
        'INSERT INTO canteens (name, location, floor, description) VALUES (?, ?, ?, ?)',
        CANTEENS
    )
    return [row[0] for row in cur.execute('SELECT id FROM canteens ORDER BY id').fetchall()]


# ---------------------------------------------------------
# 三-2、餐品分类规则：按窗口默认 + 个别菜名覆盖
# 分类：中餐 / 快餐 / 饮品 / 甜品 / 小吃 / 素食
# ---------------------------------------------------------
CATEGORY_BY_CANTEEN = {
    6: '快餐', 9: '快餐', 12: '快餐', 14: '快餐', 22: '快餐', 23: '快餐',  # 黄焖鸡/轻食/炸鸡汉堡/自选/铁板/鸡排
    16: '小吃', 20: '小吃', 21: '小吃',                                    # 煎饼侠/粥铺/水饺坊
}
CATEGORY_OVERRIDE = {
    '茶叶蛋': '小吃', '肉包': '小吃', '豆浆': '饮品',
    '素拉面': '素食', '干锅土豆片': '素食', '白粥配咸菜': '素食', '韭菜鸡蛋水饺': '素食',
    '冰可乐': '饮品', '红油抄手': '小吃', '桂花糕': '甜品', '大鸡排(单点)': '小吃',
}


def dish_category(name, canteen_idx):
    """按覆盖规则 → 窗口默认 → 中餐 的优先级返回分类"""
    return CATEGORY_OVERRIDE.get(
        name, CATEGORY_BY_CANTEEN.get(canteen_idx, '中餐'))


def seed_dishes(cur, canteen_ids):
    """写入菜品数据"""
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    rows = []
    for name, price, canteen_idx, emoji, tags, meal_types, cal, desc in DISHES:
        # canteen_idx 从 1 开始，转成真实主键
        canteen_id = canteen_ids[canteen_idx - 1]
        rows.append((name, price, canteen_id, '', emoji, tags, meal_types, cal, desc,
                     dish_category(name, canteen_idx), now))
    cur.executemany(
        '''INSERT INTO dishes
           (name, price, canteen_id, image_url, emoji, tags, meal_types, calories, description, category, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        rows
    )


def seed_users(cur):
    """写入示例用户"""
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    rows = [(u, generate_password_hash(p), n, c, role, now)
            for u, p, n, c, role in USERS]
    cur.executemany(
        'INSERT INTO users (username, password_hash, nickname, avatar_color, role, created_at) '
        'VALUES (?, ?, ?, ?, ?, ?)',
        rows
    )


def seed_reviews(cur):
    """随机生成一批评论，让评分排行榜有数据"""
    now = datetime.now()
    comments = [
        (5, '分量很足，性价比高，经常来吃', 0),
        (5, '味道稳定，从来没踩过雷', 0),
        (4, '不错，就是高峰期要排队', 0),
        (4, '味道可以，稍微有点油', 0),
        (3, '中规中矩，填饱肚子没问题', 0),
        (2, '今天做得偏咸了', 0),
        (1, '不太新鲜，不推荐', 1),
        (2, '踩雷，以后不会再吃', 1),
        (5, '回购无数次了，我的食堂最爱', 0),
        (4, '价钱合适，值得一试', 0),
    ]
    user_ids = [r[0] for r in cur.execute('SELECT id FROM users').fetchall()]
    dish_ids = [r[0] for r in cur.execute('SELECT id FROM dishes').fetchall()]
    rows = []
    for dish_id in dish_ids:
        # 每道菜随机 2~6 条评论
        for _ in range(random.randint(2, 6)):
            rating, content, is_avoid = random.choice(comments)
            uid = random.choice(user_ids)
            created = now - timedelta(days=random.randint(0, 60))
            rows.append((uid, dish_id, rating, content, is_avoid,
                         created.strftime('%Y-%m-%d %H:%M:%S')))
    cur.executemany(
        'INSERT OR IGNORE INTO reviews (user_id, dish_id, rating, content, is_avoid, created_at) VALUES (?, ?, ?, ?, ?, ?)',
        rows
    )


def seed_meal_logs(cur):
    """
    为两个用户生成近 45 天的用餐记录，让「月账单」页面有真实图表数据。
    价格会带一点随机浮动（模拟加料 / 加饭）。
    """
    zhangsan_id = cur.execute(
        'SELECT id FROM users WHERE username = ?', ('zhangsan',)).fetchone()[0]
    lisi_id = cur.execute(
        'SELECT id FROM users WHERE username = ?', ('lisi',)).fetchone()[0]

    dishes = cur.execute('SELECT id, price, meal_types FROM dishes').fetchall()
    breakfast = [d for d in dishes if '早' in d['meal_types']] or dishes

    now = datetime.now()
    rows = []
    for uid in (zhangsan_id, lisi_id):
        for day_offset in range(44, -1, -1):
            day = now - timedelta(days=day_offset)
            # 周末偶尔少记一顿，数据更真实
            if day.weekday() >= 5 and random.random() < 0.3:
                continue
            meals = ['早餐', '午餐', '晚餐']
            # 周末/月底有概率加一顿夜宵
            if random.random() < 0.25:
                meals.append('夜宵')

            for meal in meals:
                # 早餐必须从早餐类里选
                pool = breakfast if meal == '早餐' else dishes
                d = random.choice(pool)
                # 价格在原价上下浮动 ±1.5 元（加菜/加饭）
                price = round(max(1.0, d['price'] + random.uniform(-1.0, 1.5)), 2)
                hour = {'早餐': random.randint(7, 9),
                        '午餐': random.randint(11, 13),
                        '晚餐': random.randint(17, 19),
                        '夜宵': random.randint(21, 22)}[meal]
                eaten_at = day.replace(hour=hour, minute=random.randint(0, 59))
                note = random.choice(['', '', '', '加了个鸡腿', '今天心情好', '太饿了'])
                rows.append((uid, d['id'], meal, price,
                             eaten_at.strftime('%Y-%m-%d %H:%M:%S'), note))
    cur.executemany(
        '''INSERT INTO meal_logs (user_id, dish_id, meal_type, price, eaten_at, note)
           VALUES (?, ?, ?, ?, ?, ?)''',
        rows
    )
    print(f'  用餐记录：{len(rows)} 条')


def seed_favorites(cur):
    """给 zhangsan 生成几条收藏"""
    uid = cur.execute(
        'SELECT id FROM users WHERE username = ?', ('zhangsan',)).fetchone()[0]
    dish_ids = [r[0] for r in cur.execute(
        'SELECT id FROM dishes ORDER BY id LIMIT 8').fetchall()]
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    cur.executemany(
        'INSERT OR IGNORE INTO favorites (user_id, dish_id, created_at) VALUES (?, ?, ?)',
        [(uid, d, now) for d in dish_ids]
    )


def main():
    print('=' * 56)
    print('  今天吃点啥 —— 数据库初始化')
    print('=' * 56)

    if os.path.exists(DB_PATH):
        # 不删除文件（避免占用/权限问题），直接清空旧表重建
        tmp = sqlite3.connect(DB_PATH)
        tmp.execute('PRAGMA foreign_keys = OFF')
        for t in ('favorites', 'reviews', 'meal_logs', 'dishes', 'canteens', 'users'):
            tmp.execute(f'DROP TABLE IF EXISTS {t}')
        tmp.commit()
        tmp.close()
        print('* 已清空旧数据表')

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    cur = conn.cursor()

    create_tables(cur)
    print('* 数据表创建完成')

    canteen_ids = seed_canteens(cur)
    print(f'  食堂窗口：{len(canteen_ids)} 个')

    seed_dishes(cur, canteen_ids)
    dish_count = cur.execute('SELECT COUNT(*) FROM dishes').fetchone()[0]
    print(f'  菜品：{dish_count} 道')

    seed_users(cur)
    print(f'  用户：{len(USERS)} 个（密码均为 123456）')

    seed_reviews(cur)
    review_count = cur.execute('SELECT COUNT(*) FROM reviews').fetchone()[0]
    print(f'  评论：{review_count} 条')

    seed_meal_logs(cur)
    seed_favorites(cur)

    conn.commit()
    conn.close()

    print('-' * 56)
    print(f'  数据库文件：{DB_PATH}')
    print('  初始化完成！接下来运行： python app.py')
    print('=' * 56)


if __name__ == '__main__':
    main()
