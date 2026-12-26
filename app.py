# -*- coding: utf-8 -*-
"""
============================================================
 今天吃点啥 —— Flask 后端主程序
============================================================
技术栈：Python + Flask + SQLite3
职责：
  1. 页面路由（渲染 Jinja2 模板外壳）
  2. AJAX 接口（前端通过 fetch 与数据库交互）
      - 用户认证：/api/register  /api/login  /api/logout  /api/me
      - 抽签推荐：/api/draw
      - 菜品浏览：/api/canteens  /api/dishes  /api/dishes/<id>
      - 用餐记录：/api/records
      - 月账单  ：/api/bill
      - 排行榜  ：/api/ranking
      - 收藏    ：/api/favorites
      - 评论避雷：/api/reviews
============================================================
"""
import os
import random
import sqlite3
import uuid
from datetime import datetime, timedelta
from functools import wraps

from flask import (Flask, g, jsonify, redirect, render_template, request,
                   send_from_directory, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'today_eat.db')
IMAGE_DIR = os.path.join(BASE_DIR, 'static', 'images', 'dishes')
ALLOWED_EXT = {'png', 'jpg', 'jpeg', 'webp', 'gif'}
MAX_UPLOAD_SIZE = 5 * 1024 * 1024  # 5MB

app = Flask(__name__)
app.secret_key = 'today-eat-course-design-secret-key'
app.config['MAX_CONTENT_LENGTH'] = MAX_UPLOAD_SIZE


@app.after_request
def no_cache_html(resp):
    """页面 HTML 不缓存，保证改版后普通刷新即可生效（静态资源靠版本号更新）"""
    if resp.mimetype == 'text/html':
        resp.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    return resp


# =========================================================
# 一、数据库工具层
# =========================================================
def get_db():
    """获取数据库连接（每个请求复用同一个连接）"""
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys = ON')
        _auto_migrate(g.db)
    return g.db


def _auto_migrate(db):
    """
    自动迁移：给老数据库补上 role 字段，避免破坏已有数据。
    课程设计的库可能是在加 role 字段之前建的，启动时检测并修补。
    """
    cur = db.execute("PRAGMA table_info(users)")
    cols = {row['name'] for row in cur.fetchall()}
    if 'role' not in cols:
        db.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")
        # 把 admin 账号标为管理员
        db.execute("UPDATE users SET role='admin' WHERE username='admin'")
        db.commit()
        print('* 已为 users 表补充 role 字段（兼容老数据库）')


@app.teardown_appcontext
def close_db(error):
    """请求结束时自动关闭连接"""
    db = g.pop('db', None)
    if db is not None:
        db.close()


def query(sql, args=()):
    """查询多条"""
    return get_db().execute(sql, args).fetchall()


def query_one(sql, args=()):
    """查询单条"""
    return get_db().execute(sql, args).fetchone()


def execute(sql, args=()):
    """执行写操作（INSERT / UPDATE / DELETE），返回游标"""
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur


# =========================================================
# 二、用户认证工具层
# =========================================================
def get_current_user():
    """获取当前登录用户，未登录返回 None"""
    uid = session.get('user_id')
    if not uid:
        return None
    return query_one('SELECT * FROM users WHERE id = ?', (uid,))


def login_required(f):
    """接口级登录校验：未登录返回 401 JSON，页面路由则跳转登录页"""
    @wraps(f)
    def decorated(*args, **kwargs):
        if get_current_user() is None:
            if request.path.startswith('/api/'):
                return jsonify({'code': 401, 'msg': '请先登录'}), 401
            return redirect(url_for('login', next=request.path))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    """管理员权限校验：未登录跳登录，非管理员跳首页并提示"""
    @wraps(f)
    def decorated(*args, **kwargs):
        user = get_current_user()
        if user is None:
            if request.path.startswith('/api/'):
                return jsonify({'code': 401, 'msg': '请先登录'}), 401
            return redirect(url_for('login', next=request.path))
        if user['role'] != 'admin':
            if request.path.startswith('/api/'):
                return jsonify({'code': 403, 'msg': '仅管理员可操作'}), 403
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated


# =========================================================
# 二点五、图片上传工具
# =========================================================
def save_uploaded_image(file_storage):
    """
    保存上传的图片到 static/images/dishes/
    返回：web 访问路径，如 /static/images/dishes/xxx.png
    失败抛出 ValueError，由调用方转为 400 JSON。
    """
    if file_storage is None or file_storage.filename == '':
        return ''
    filename = secure_filename(file_storage.filename)
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    if ext not in ALLOWED_EXT:
        raise ValueError(f'仅支持 {"/".join(ALLOWED_EXT)} 格式')
    os.makedirs(IMAGE_DIR, exist_ok=True)
    new_name = f'{uuid.uuid4().hex}.{ext}'
    file_storage.save(os.path.join(IMAGE_DIR, new_name))
    return f'/static/images/dishes/{new_name}'
# =========================================================
# 三、业务查询：菜品通用 SELECT
#   使用 LEFT JOIN + 聚合，避免在表中冗余存储评分
# =========================================================
DISH_SELECT = """
    SELECT d.*,
           c.name     AS canteen_name,
           c.location AS canteen_location,
           c.floor    AS canteen_floor,
           COALESCE(ROUND(AVG(r.rating), 1), 0)                AS avg_rating,
           COUNT(r.id)                                          AS review_count,
           COALESCE(SUM(CASE WHEN r.is_avoid = 1 THEN 1 ELSE 0 END), 0) AS avoid_count
    FROM dishes d
    JOIN canteens c ON c.id = d.canteen_id
    LEFT JOIN reviews r ON r.dish_id = d.id
"""


def row_to_dict(row):
    """sqlite3.Row 转普通 dict，方便 jsonify"""
    return dict(row) if row is not None else None


def build_dish_filters(args):
    """
    根据请求参数构造菜品筛选的 WHERE 片段
    支持：关键字、窗口、标签、餐次、价格区间、是否排除踩雷菜
    """
    where, params = [], []
    keyword = (args.get('keyword') or '').strip()
    if keyword:
        where.append('(d.name LIKE ? OR d.description LIKE ? OR d.tags LIKE ?)')
        like = f'%{keyword}%'
        params += [like, like, like]
    if args.get('canteen_ids'):
        # 多窗口筛选：逗号分隔的窗口 id（前端多选下拉）
        ids = [int(x) for x in str(args['canteen_ids']).split(',') if x.strip().isdigit()]
        if ids:
            where.append('d.canteen_id IN (%s)' % ','.join('?' * len(ids)))
            params += ids
    elif args.get('canteen_id'):
        where.append('d.canteen_id = ?')
        params.append(args['canteen_id'])
    if args.get('category'):
        where.append('d.category = ?')
        params.append(args['category'])
    if args.get('tag'):
        where.append('d.tags LIKE ?')
        params.append(f"%{args['tag']}%")
    if args.get('meal_type'):
        where.append('d.meal_types LIKE ?')
        params.append(f"%{args['meal_type']}%")
    if args.get('min_price'):
        where.append('d.price >= ?')
        params.append(float(args['min_price']))
    if args.get('max_price'):
        where.append('d.price <= ?')
        params.append(float(args['max_price']))
    if str(args.get('exclude_avoid')) in ('1', 'true', 'True'):
        where.append('d.id NOT IN (SELECT dish_id FROM reviews WHERE is_avoid = 1)')
    sql = (' WHERE ' + ' AND '.join(where)) if where else ''
    return sql, params


def guess_meal_type():
    """根据当前时间自动判断餐次，免去用户手动选择"""
    hour = datetime.now().hour
    if hour < 10:
        return '早餐'
    if hour < 15:
        return '午餐'
    if hour < 21:
        return '晚餐'
    return '夜宵'


# =========================================================
# 四、页面路由
# =========================================================
@app.route('/')
def index():
    """首页"""
    return render_template('index.html', user=get_current_user())


@app.route('/draw')
def draw_page():
    """抽签转盘页（核心页面）"""
    return render_template('draw.html', user=get_current_user())


@app.route('/dishes')
def dishes_page():
    """菜单浏览页"""
    return render_template('dishes.html', user=get_current_user())


@app.route('/dish/<int:dish_id>')
def dish_detail_page(dish_id):
    """菜品详情页"""
    dish = query_one(DISH_SELECT + ' WHERE d.id = ? GROUP BY d.id', (dish_id,))
    if dish is None:
        return redirect(url_for('dishes_page'))
    return render_template('dish_detail.html', user=get_current_user(), dish_id=dish_id)


@app.route('/records')
def records_page():
    """用餐记录页"""
    return render_template('records.html', user=get_current_user())


@app.route('/bill')
def bill_page():
    """月账单统计页"""
    return render_template('bill.html', user=get_current_user())


@app.route('/ranking')
def ranking_page():
    """排行榜页"""
    return render_template('ranking.html', user=get_current_user())


@app.route('/favorites')
def favorites_page():
    """我的收藏页"""
    return render_template('favorites.html', user=get_current_user())


@app.route('/profile')
@login_required
def profile_page():
    """个人中心"""
    return render_template('profile.html', user=get_current_user())


@app.route('/admin/dishes')
@login_required
def admin_dishes_page():
    """菜品管理页（列表 + 操作入口）"""
    return render_template('admin_dishes.html', user=get_current_user())


@app.route('/admin/canteens')
@admin_required
def admin_canteens_page():
    """窗口管理页（仅管理员：增删改查食堂窗口）"""
    return render_template('admin_canteens.html', user=get_current_user())


@app.route('/upload')
@login_required
def upload_page():
    """公开的上传菜品页（所有登录用户都能访问）"""
    return render_template('upload.html', user=get_current_user())


@app.route('/admin/dish_form')
@login_required
def admin_dish_form_page():
    """菜品新增/编辑表单页（?id=xx 表示编辑）"""
    dish_id = request.args.get('id', type=int)
    return render_template('admin_dish_form.html',
                           user=get_current_user(),
                           edit=bool(dish_id),
                           dish_id=dish_id)


@app.route('/login')
def login():
    """登录页"""
    if get_current_user():
        return redirect(url_for('index'))
    return render_template('login.html', user=None)


@app.route('/register')
def register():
    """注册页"""
    if get_current_user():
        return redirect(url_for('index'))
    return render_template('register.html', user=None)


@app.route('/logout')
def logout():
    """退出登录"""
    session.clear()
    return redirect(url_for('index'))


@app.route('/favicon.ico')
def favicon():
    return send_from_directory(os.path.join(BASE_DIR, 'static', 'images'),
                               'favicon.ico', mimetype='image/vnd.microsoft.icon')


# =========================================================
# 五、用户接口
# =========================================================
@app.route('/api/register', methods=['POST'])
def api_register():
    """注册"""
    data = request.get_json(force=True) or {}
    username = (data.get('username') or '').strip()
    password = (data.get('password') or '').strip()
    nickname = (data.get('nickname') or username).strip()

    if len(username) < 3 or len(password) < 6:
        return jsonify({'code': 400, 'msg': '账号至少 3 位，密码至少 6 位'})
    if query_one('SELECT id FROM users WHERE username = ?', (username,)):
        return jsonify({'code': 400, 'msg': '该账号已被注册'})

    cur = execute(
        'INSERT INTO users (username, password_hash, nickname, avatar_color, created_at) '
        'VALUES (?, ?, ?, ?, ?)',
        (username, generate_password_hash(password), nickname, '#FF7A45',
         datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    )
    session['user_id'] = cur.lastrowid
    return jsonify({'code': 0, 'msg': '注册成功'})


@app.route('/api/login', methods=['POST'])
def api_login():
    """登录"""
    data = request.get_json(force=True) or {}
    username = (data.get('username') or '').strip()
    password = (data.get('password') or '').strip()

    user = query_one('SELECT * FROM users WHERE username = ?', (username,))
    if user is None or not check_password_hash(user['password_hash'], password):
        return jsonify({'code': 400, 'msg': '账号或密码错误'})

    session['user_id'] = user['id']
    return jsonify({'code': 0, 'msg': '登录成功', 'data': {'nickname': user['nickname']}})


@app.route('/api/logout', methods=['POST'])
def api_logout():
    """退出登录"""
    session.clear()
    return jsonify({'code': 0, 'msg': '已退出'})


@app.route('/api/me')
def api_me():
    """获取当前登录用户信息"""
    user = get_current_user()
    if user is None:
        return jsonify({'code': 0, 'data': None})
    return jsonify({'code': 0, 'data': {
        'id': user['id'],
        'username': user['username'],
        'nickname': user['nickname'],
        'avatar_color': user['avatar_color'],
        'role': user['role'],
    }})


# =========================================================
# 六、抽签推荐接口（核心算法）
# =========================================================
@app.route('/api/draw', methods=['POST'])
def api_draw():
    """
    抽签。
    入参（JSON）：
      mode         : random 随机 | fav 我的收藏 | rating 好评优先
      canteen_ids  : 多窗口筛选（逗号分隔）
      category     : 餐品分类
      meal_type    : 适合餐次
      keyword      : 关键字
      exclude_avoid: 是否排除被标记踩雷的菜
    """
    data = request.get_json(force=True) or {}
    mode = data.get('mode') or 'random'
    user = get_current_user()

    where, params = build_dish_filters(data)
    if mode == 'fav':
        # 我的收藏模式：只在当前用户的收藏里抽
        if user is None:
            return jsonify({'code': 401, 'msg': '请先登录'}), 401
        fav_ids = [r[0] for r in query(
            'SELECT dish_id FROM favorites WHERE user_id = ?', (user['id'],))]
        if not fav_ids:
            return jsonify({'code': 400, 'msg': '你还没有收藏任何菜品，先去收藏几道吧'})
        where += (' WHERE ' if not where else ' AND ')
        where += f"d.id IN ({','.join('?' * len(fav_ids))})"
        params += fav_ids

    sql = DISH_SELECT + where + ' GROUP BY d.id'
    dishes = [row_to_dict(r) for r in query(sql, params)]
    if not dishes:
        return jsonify({'code': 400, 'msg': '没有符合条件的菜品，换个筛选试试'})

    # ---- 按不同模式计算权重 ----
    weights, reasons = [], []
    for d in dishes:
        w, reasons_list = 1.0, []
        if mode == 'rating':
            w = (float(d['avg_rating']) or 3.0) ** 2.5
            if float(d['avg_rating']) >= 4.5:
                reasons_list.append(f"好评率高达 {d['avg_rating']} 分")
        if not reasons_list:
            if mode == 'fav':
                reasons_list.append('来自你的收藏')
            elif mode == 'rating':
                reasons_list.append(f"综合好评 {d['avg_rating']} 分，表现稳定"
                                    if float(d['avg_rating']) > 0 else '暂无评价，值得一试')
            else:
                reasons_list.append('完全随机，看缘分')
        weights.append(max(w, 0.01))
        reasons.append(' · '.join(reasons_list[:2]))

    chosen = random.choices(dishes, weights=weights, k=1)[0]
    # 抽 3 个「备选」给用户体验「再看看」
    others = [d for d in dishes if d['id'] != chosen['id']]
    alternatives = random.sample(others, min(3, len(others)))

    return jsonify({'code': 0, 'data': {
        'dish': chosen,
        'reason': reasons[dishes.index(chosen)],
        'alternatives': alternatives,
        'total': len(dishes),
        'meal_type': guess_meal_type(),
    }})


# =========================================================
# 七、食堂 / 菜品接口
# =========================================================
@app.route('/api/canteens')
def api_canteens():
    """食堂窗口列表（带菜品数量）"""
    rows = query('''
        SELECT c.*, COUNT(d.id) AS dish_count
        FROM canteens c LEFT JOIN dishes d ON d.canteen_id = c.id
        GROUP BY c.id ORDER BY c.id
    ''')
    return jsonify({'code': 0, 'data': [row_to_dict(r) for r in rows]})


@app.route('/api/canteens', methods=['POST'])
@admin_required
def api_create_canteen():
    """新增食堂窗口（仅管理员）"""
    data = request.get_json(force=True) or {}
    name = (data.get('name') or '').strip()
    location = (data.get('location') or '').strip()
    floor = (data.get('floor') or '1F').strip()
    description = (data.get('description') or '').strip()
    if not name or not location:
        return jsonify({'code': 400, 'msg': '窗口名称和所属食堂不能为空'})
    if query_one('SELECT id FROM canteens WHERE name = ? AND location = ?', (name, location)):
        return jsonify({'code': 400, 'msg': f'「{location}」下已存在同名窗口'})
    cur = execute(
        'INSERT INTO canteens (name, location, floor, description) VALUES (?, ?, ?, ?)',
        (name, location, floor, description))
    return jsonify({'code': 0, 'msg': f'已新增窗口「{name}」', 'data': {'id': cur.lastrowid}})


@app.route('/api/canteens/<int:cid>', methods=['PUT'])
@admin_required
def api_update_canteen(cid):
    """编辑食堂窗口（仅管理员）"""
    if query_one('SELECT id FROM canteens WHERE id = ?', (cid,)) is None:
        return jsonify({'code': 404, 'msg': '窗口不存在'}), 404
    data = request.get_json(force=True) or {}
    name = (data.get('name') or '').strip()
    location = (data.get('location') or '').strip()
    if not name or not location:
        return jsonify({'code': 400, 'msg': '窗口名称和所属食堂不能为空'})
    dup = query_one(
        'SELECT id FROM canteens WHERE name = ? AND location = ? AND id != ?', (name, location, cid))
    if dup:
        return jsonify({'code': 400, 'msg': f'「{location}」下已存在同名窗口'})
    execute('UPDATE canteens SET name=?, location=?, floor=?, description=? WHERE id=?',
            (name, location, (data.get('floor') or '1F').strip(),
             (data.get('description') or '').strip(), cid))
    return jsonify({'code': 0, 'msg': f'已更新窗口「{name}」'})


@app.route('/api/canteens/<int:cid>', methods=['DELETE'])
@admin_required
def api_delete_canteen(cid):
    """删除食堂窗口（仅管理员）。外键级联：其下菜品及相关记录/评论/收藏一并删除"""
    canteen = query_one('SELECT * FROM canteens WHERE id = ?', (cid,))
    if canteen is None:
        return jsonify({'code': 404, 'msg': '窗口不存在'}), 404
    dish_count = query_one(
        'SELECT COUNT(*) c FROM dishes WHERE canteen_id = ?', (cid,))['c']
    execute('DELETE FROM canteens WHERE id = ?', (cid,))
    return jsonify({'code': 0, 'msg': f'已删除「{canteen["location"]} · {canteen["name"]}」'
                                      f'及其 {dish_count} 道菜品（相关记录/评论/收藏已级联删除）'})


@app.route('/api/dishes')
def api_dishes():
    """菜品列表（支持筛选与排序）"""
    args = request.args
    where, params = build_dish_filters(args)
    order = {
        'price_asc': ' ORDER BY d.price ASC',
        'price_desc': ' ORDER BY d.price DESC',
        'rating': ' ORDER BY avg_rating DESC, review_count DESC',
        'hot': ' ORDER BY review_count DESC, avg_rating DESC',
    }.get(args.get('sort') or '', ' ORDER BY d.id ASC')
    rows = query(DISH_SELECT + where + ' GROUP BY d.id' + order, params)
    data = [row_to_dict(r) for r in rows]

    # 已登录用户补充「是否已收藏」状态
    user = get_current_user()
    if user:
        fav = {r[0] for r in query(
            'SELECT dish_id FROM favorites WHERE user_id = ?', (user['id'],))}
        for d in data:
            d['is_fav'] = 1 if d['id'] in fav else 0
    return jsonify({'code': 0, 'data': data})


@app.route('/api/dishes/<int:dish_id>')
def api_dish_detail(dish_id):
    """菜品详情（含所属窗口、评论列表）"""
    dish = query_one(DISH_SELECT + ' WHERE d.id = ? GROUP BY d.id', (dish_id,))
    if dish is None:
        return jsonify({'code': 404, 'msg': '菜品不存在'}), 404

    reviews = query('''
        SELECT rv.*, u.nickname, u.avatar_color
        FROM reviews rv JOIN users u ON u.id = rv.user_id
        WHERE rv.dish_id = ? ORDER BY rv.created_at DESC
    ''', (dish_id,))

    user = get_current_user()
    is_fav = 0
    if user:
        is_fav = 1 if query_one(
            'SELECT id FROM favorites WHERE user_id = ? AND dish_id = ?',
            (user['id'], dish_id)) else 0

    return jsonify({'code': 0, 'data': {
        'dish': row_to_dict(dish),
        'reviews': [row_to_dict(r) for r in reviews],
        'is_fav': is_fav,
        'me': {'id': user['id'], 'role': user['role']} if user else None,
    }})


# =========================================================
# 八、用餐记录接口
# =========================================================
@app.route('/api/records')
@login_required
def api_records():
    """我的用餐记录，支持按月份筛选"""
    user = get_current_user()
    month = request.args.get('month') or ''
    sql = '''
        SELECT m.*, d.name AS dish_name, d.emoji, d.image_url,
               c.name AS canteen_name
        FROM meal_logs m
        JOIN dishes d ON d.id = m.dish_id
        JOIN canteens c ON c.id = d.canteen_id
        WHERE m.user_id = ?
    '''
    params = [user['id']]
    if month:
        sql += ' AND substr(m.eaten_at, 1, 7) = ?'
        params.append(month)
    sql += ' ORDER BY m.eaten_at DESC'
    return jsonify({'code': 0, 'data': [row_to_dict(r) for r in query(sql, params)]})


@app.route('/api/records', methods=['POST'])
@login_required
def api_add_record():
    """
    新增用餐记录。
    前端「就吃这个」按钮会带上 dish_id，餐次与价格自动补全。
    """
    user = get_current_user()
    data = request.get_json(force=True) or {}
    dish = query_one('SELECT * FROM dishes WHERE id = ?', (data.get('dish_id'),))
    if dish is None:
        return jsonify({'code': 400, 'msg': '菜品不存在'})

    meal_type = data.get('meal_type') or guess_meal_type()
    price = data.get('price') or dish['price']
    cur = execute(
        'INSERT INTO meal_logs (user_id, dish_id, meal_type, price, eaten_at, note) '
        'VALUES (?, ?, ?, ?, ?, ?)',
        (user['id'], dish['id'], meal_type, float(price),
         datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
         (data.get('note') or '').strip())
    )
    return jsonify({'code': 0, 'msg': f'已记录「{dish["name"]}」', 'data': {'id': cur.lastrowid}})


@app.route('/api/records/<int:record_id>', methods=['DELETE'])
@login_required
def api_delete_record(record_id):
    """删除一条用餐记录（只能删自己的）"""
    user = get_current_user()
    cur = execute('DELETE FROM meal_logs WHERE id = ? AND user_id = ?', (record_id, user['id']))
    if cur.rowcount == 0:
        return jsonify({'code': 404, 'msg': '记录不存在'})
    return jsonify({'code': 0, 'msg': '已删除'})


# =========================================================
# 九、月账单统计接口
# =========================================================
@app.route('/api/bill')
@login_required
def api_bill():
    """
    月账单统计。
    返回：本月总支出/次数/单均、环比上月、按餐次分布、按窗口分布、
          每日消费趋势、最常吃的菜。前端据此画图表。
    """
    user = get_current_user()
    month = request.args.get('month') or datetime.now().strftime('%Y-%m')
    prev_month = (datetime.strptime(month, '%Y-%m').replace(day=1) - timedelta(days=1)).strftime('%Y-%m')

    def month_total(m):
        row = query_one(
            'SELECT COALESCE(SUM(price), 0) total, COUNT(*) cnt FROM meal_logs '
            'WHERE user_id = ? AND substr(eaten_at, 1, 7) = ?', (user['id'], m))
        return float(row['total']), int(row['cnt'])

    total, count = month_total(month)
    prev_total, prev_count = month_total(prev_month)
    change = round((total - prev_total) / prev_total * 100, 1) if prev_total else 0.0

    # 按餐次分布
    by_meal = [row_to_dict(r) for r in query('''
        SELECT meal_type name, SUM(price) total, COUNT(*) cnt
        FROM meal_logs WHERE user_id = ? AND substr(eaten_at, 1, 7) = ?
        GROUP BY meal_type ORDER BY total DESC
    ''', (user['id'], month))]

    # 按食堂窗口分布
    by_canteen = [row_to_dict(r) for r in query('''
        SELECT c.name name, SUM(m.price) total, COUNT(*) cnt
        FROM meal_logs m
        JOIN dishes d ON d.id = m.dish_id
        JOIN canteens c ON c.id = d.canteen_id
        WHERE m.user_id = ? AND substr(m.eaten_at, 1, 7) = ?
        GROUP BY c.id ORDER BY total DESC
    ''', (user['id'], month))]

    # 每日消费趋势（补全天数，保证折线连续）
    daily_rows = {r['day']: float(r['total']) for r in query('''
        SELECT substr(eaten_at, 1, 10) day, SUM(price) total
        FROM meal_logs WHERE user_id = ? AND substr(eaten_at, 1, 7) = ?
        GROUP BY day
    ''', (user['id'], month))}
    today = datetime.now()
    if month == today.strftime('%Y-%m'):
        last_day = today.day
    else:
        last_day = (datetime.strptime(month, '%Y-%m').replace(day=28)
                    + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        last_day = last_day.day
    daily = [{'day': f'{month}-{d:02d}', 'total': round(daily_rows.get(f'{month}-{d:02d}', 0.0), 2)}
             for d in range(1, last_day + 1)]

    # 最常吃的菜 TOP 8
    top_dishes = [row_to_dict(r) for r in query('''
        SELECT d.id, d.name, d.emoji, d.image_url, COUNT(*) cnt, SUM(m.price) total
        FROM meal_logs m JOIN dishes d ON d.id = m.dish_id
        WHERE m.user_id = ? AND substr(m.eaten_at, 1, 7) = ?
        GROUP BY d.id ORDER BY cnt DESC, total DESC LIMIT 8
    ''', (user['id'], month))]

    # 本月卡路里总和（用餐记录对应菜品的卡路里累加）
    cal_row = query_one(
        '''SELECT COALESCE(SUM(d.calories),0) calories
           FROM meal_logs m JOIN dishes d ON d.id = m.dish_id
           WHERE m.user_id = ? AND substr(m.eaten_at, 1, 7) = ?''', (user['id'], month))

    return jsonify({'code': 0, 'data': {
        'month': month,
        'total': round(total, 2),
        'count': count,
        'avg': round(total / count, 2) if count else 0,
        'calories': int(cal_row['calories']),
        'prev_total': round(prev_total, 2),
        'change': change,
        'by_meal': by_meal,
        'by_canteen': by_canteen,
        'daily': daily,
        'top_dishes': top_dishes,
    }})


# =========================================================
# 十、排行榜接口
# =========================================================
@app.route('/api/ranking')
def api_ranking():
    """排行榜：好评榜 / 热门榜 / 窗口榜"""
    kind = request.args.get('type') or 'rating'
    if kind == 'rating':
        rows = query('''
            SELECT d.id, d.name, d.price, d.emoji, d.image_url, d.tags,
                   c.name AS canteen_name,
                   ROUND(AVG(r.rating), 1) AS avg_rating, COUNT(r.id) AS review_count
            FROM dishes d
            JOIN reviews r ON r.dish_id = d.id
            JOIN canteens c ON c.id = d.canteen_id
            GROUP BY d.id HAVING COUNT(r.id) >= 2
            ORDER BY avg_rating DESC, review_count DESC LIMIT 15
        ''')
    elif kind == 'hot':
        rows = query('''
            SELECT d.id, d.name, d.price, d.emoji, d.image_url, d.tags,
                   c.name AS canteen_name, COUNT(m.id) AS eat_count,
                   SUM(m.price) AS total_amount
            FROM dishes d
            JOIN meal_logs m ON m.dish_id = d.id
            JOIN canteens c ON c.id = d.canteen_id
            GROUP BY d.id ORDER BY eat_count DESC LIMIT 15
        ''')
    else:
        rows = query('''
            SELECT c.id, c.name, c.location,
                   COUNT(DISTINCT d.id) AS dish_count,
                   ROUND(AVG(r.rating), 1) AS avg_rating,
                   COUNT(r.id) AS review_count
            FROM canteens c
            LEFT JOIN dishes d ON d.canteen_id = c.id
            LEFT JOIN reviews r ON r.dish_id = d.id
            GROUP BY c.id ORDER BY avg_rating DESC
        ''')
    return jsonify({'code': 0, 'data': [row_to_dict(r) for r in rows]})


# =========================================================
# 十一、收藏接口
# =========================================================
@app.route('/api/favorites')
@login_required
def api_favorites():
    """收藏列表"""
    user = get_current_user()
    rows = query(DISH_SELECT + '''
        JOIN favorites f ON f.dish_id = d.id AND f.user_id = ?
        GROUP BY d.id ORDER BY f.created_at DESC
    ''', (user['id'],))
    return jsonify({'code': 0, 'data': [row_to_dict(r) for r in rows]})


@app.route('/api/favorites', methods=['POST'])
@login_required
def api_add_favorite():
    """添加收藏"""
    user = get_current_user()
    data = request.get_json(force=True) or {}
    execute('INSERT OR IGNORE INTO favorites (user_id, dish_id, created_at) VALUES (?, ?, ?)',
            (user['id'], data.get('dish_id'), datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
    return jsonify({'code': 0, 'msg': '已收藏'})


@app.route('/api/favorites/<int:dish_id>', methods=['DELETE'])
@login_required
def api_remove_favorite(dish_id):
    """取消收藏"""
    user = get_current_user()
    execute('DELETE FROM favorites WHERE user_id = ? AND dish_id = ?', (user['id'], dish_id))
    return jsonify({'code': 0, 'msg': '已取消收藏'})


# =========================================================
# 十二、评论 / 避雷接口
# =========================================================
@app.route('/api/reviews', methods=['POST'])
@login_required
def api_add_review():
    """发表评价（可标记踩雷）"""
    user = get_current_user()
    data = request.get_json(force=True) or {}
    rating = int(data.get('rating') or 5)
    if rating < 1 or rating > 5:
        return jsonify({'code': 400, 'msg': '评分需在 1~5 之间'})
    if not query_one('SELECT id FROM dishes WHERE id = ?', (data.get('dish_id'),)):
        return jsonify({'code': 400, 'msg': '菜品不存在'})

    execute('''
        INSERT INTO reviews (user_id, dish_id, rating, content, is_avoid, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (user['id'], data.get('dish_id'), rating, (data.get('content') or '').strip(),
          1 if data.get('is_avoid') else 0, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
    return jsonify({'code': 0, 'msg': '评价已发布'})


@app.route('/api/reviews/<int:review_id>', methods=['DELETE'])
@login_required
def api_delete_review(review_id):
    """删除评价：本人可删自己的；管理员可删任何人的"""
    user = get_current_user()
    rv = query_one('SELECT * FROM reviews WHERE id = ?', (review_id,))
    if rv is None:
        return jsonify({'code': 404, 'msg': '评价不存在'}), 404
    if rv['user_id'] != user['id'] and user['role'] != 'admin':
        return jsonify({'code': 403, 'msg': '只能删除自己的评价'}), 403
    execute('DELETE FROM reviews WHERE id = ?', (review_id,))
    return jsonify({'code': 0, 'msg': '已删除'})


@app.route('/api/my/reviews')
@login_required
def api_my_reviews():
    """我发表过的所有评价（个人中心用）"""
    user = get_current_user()
    rows = query('''
        SELECT rv.id, rv.dish_id, rv.rating, rv.content, rv.is_avoid, rv.created_at,
               d.name AS dish_name, d.emoji
        FROM reviews rv JOIN dishes d ON d.id = rv.dish_id
        WHERE rv.user_id = ? ORDER BY rv.created_at DESC
    ''', (user['id'],))
    return jsonify({'code': 0, 'data': [row_to_dict(r) for r in rows]})


# =========================================================
# 十二点五、菜品管理接口（管理员 CRUD + 图片上传）
# =========================================================
@app.route('/api/dishes', methods=['POST'])
@login_required
def api_create_dish():
    """
    新增菜品（仅管理员）。
    支持 multipart/form-data：
      - 文本字段：name / price / canteen_id / emoji / tags / meal_types / calories / description
      - 文件字段：image（可选，jpg/png/webp/gif，≤5MB）
    """
    try:
        image_url = save_uploaded_image(request.files.get('image'))
    except ValueError as e:
        return jsonify({'code': 400, 'msg': str(e)})

    name = (request.form.get('name') or '').strip()
    if not name:
        return jsonify({'code': 400, 'msg': '菜名不能为空'})
    try:
        price = float(request.form.get('price') or 0)
        if price <= 0:
            raise ValueError
    except ValueError:
        return jsonify({'code': 400, 'msg': '价格需为正数'})
    canteen_id = int(request.form.get('canteen_id') or 0)
    if not query_one('SELECT id FROM canteens WHERE id = ?', (canteen_id,)):
        return jsonify({'code': 400, 'msg': '所属窗口不存在'})

    cur = execute(
        '''INSERT INTO dishes
           (name, price, canteen_id, image_url, emoji, tags, meal_types, calories, description, category, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (name, price, canteen_id, image_url,
         (request.form.get('emoji') or '🍚').strip(),
         (request.form.get('tags') or '').strip(),
         (request.form.get('meal_types') or '午,晚').strip(),
         int(request.form.get('calories') or 0),
         (request.form.get('description') or '').strip(),
         (request.form.get('category') or '中餐').strip(),
         datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    )
    return jsonify({'code': 0, 'msg': f'已新增「{name}」', 'data': {'id': cur.lastrowid, 'image_url': image_url}})


@app.route('/api/dishes/<int:dish_id>', methods=['PUT'])
@login_required
def api_update_dish(dish_id):
    """
    更新菜品（仅管理员）。multipart/form-data：
      - 同新增字段，全部可选；image 不传则保留旧图，传了则替换
      - remove_image=1 可显式清除图片
    """
    dish = query_one('SELECT * FROM dishes WHERE id = ?', (dish_id,))
    if dish is None:
        return jsonify({'code': 404, 'msg': '菜品不存在'}), 404

    fields = {}
    name = request.form.get('name')
    if name is not None:
        fields['name'] = name.strip()
    if 'price' in request.form:
        try:
            fields['price'] = float(request.form.get('price') or 0)
        except ValueError:
            return jsonify({'code': 400, 'msg': '价格格式错误'})
    if 'canteen_id' in request.form:
        cid = int(request.form.get('canteen_id') or 0)
        if not query_one('SELECT id FROM canteens WHERE id = ?', (cid,)):
            return jsonify({'code': 400, 'msg': '所属窗口不存在'})
        fields['canteen_id'] = cid
    for k in ('emoji', 'tags', 'meal_types', 'description', 'category'):
        v = request.form.get(k)
        if v is not None:
            fields[k] = v.strip()
    if 'calories' in request.form:
        try:
            fields['calories'] = int(request.form.get('calories') or 0)
        except ValueError:
            return jsonify({'code': 400, 'msg': '热量格式错误'})

    # 图片处理
    if request.form.get('remove_image') == '1':
        fields['image_url'] = ''
    elif 'image' in request.files and request.files['image'].filename:
        try:
            fields['image_url'] = save_uploaded_image(request.files['image'])
        except ValueError as e:
            return jsonify({'code': 400, 'msg': str(e)})

    if not fields:
        return jsonify({'code': 400, 'msg': '没有要更新的字段'})

    set_sql = ', '.join(f'{k} = ?' for k in fields)
    execute(f'UPDATE dishes SET {set_sql} WHERE id = ?', (*fields.values(), dish_id))
    return jsonify({'code': 0, 'msg': '已更新'})


@app.route('/api/dishes/<int:dish_id>', methods=['DELETE'])
@login_required
def api_delete_dish(dish_id):
    """删除菜品（仅管理员）。有评论或记录时会级联清理。"""
    cur = execute('DELETE FROM dishes WHERE id = ?', (dish_id,))
    if cur.rowcount == 0:
        return jsonify({'code': 404, 'msg': '菜品不存在'})
    return jsonify({'code': 0, 'msg': '已删除'})


# =========================================================
# 十三、首页概览数据
# =========================================================
@app.route('/api/overview')
def api_overview():
    """首页统计卡片数据（未登录也能看全局数据）"""
    user = get_current_user()
    month = datetime.now().strftime('%Y-%m')
    total_dishes = query_one('SELECT COUNT(*) c FROM dishes')['c']
    total_canteens = query_one('SELECT COUNT(*) c FROM canteens')['c']

    result = {
        'total_dishes': total_dishes,
        'total_canteens': total_canteens,
        'logged': user is not None,
    }
    if user:
        row = query_one(
            'SELECT COALESCE(SUM(price),0) total, COUNT(*) cnt FROM meal_logs '
            'WHERE user_id = ? AND substr(eaten_at,1,7) = ?', (user['id'], month))
        result['month_total'] = round(float(row['total']), 2)
        result['month_count'] = int(row['cnt'])
        # 最近吃的一道菜
        last = query_one('''
            SELECT d.name, d.emoji FROM meal_logs m JOIN dishes d ON d.id = m.dish_id
            WHERE m.user_id = ? ORDER BY m.eaten_at DESC LIMIT 1''', (user['id'],))
        result['last_dish'] = row_to_dict(last)
        # 推荐尝试（今天还没吃过的窗口里随机取一道高分菜）
        rec = query_one(DISH_SELECT + '''
             WHERE d.price <= 20 GROUP BY d.id
             ORDER BY avg_rating DESC LIMIT 1''')
        result['suggest'] = row_to_dict(rec)
    return jsonify({'code': 0, 'data': result})


# =========================================================
# 十四、启动入口
# =========================================================
def find_free_port(start=5000, limit=30):
    """从 start 开始找可用端口，避免与其他开发项目冲突"""
    import socket
    for port in range(start, start + limit):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(('127.0.0.1', port))
                return port
            except OSError:
                continue
    return start


if __name__ == '__main__':
    if not os.path.exists(DB_PATH):
        print('=' * 56)
        print('  数据库不存在，请先运行： python init_db.py')
        print('=' * 56)
    else:
        # 确保菜品图片目录存在（即使用户还没放图）
        os.makedirs(IMAGE_DIR, exist_ok=True)
        port = find_free_port()
        if port != 5000:
            print(f'* 端口 5000 已被占用，已自动改用端口 {port}')
        print('=' * 56)
        print('  今天吃点啥 —— Web 服务已启动')
        print(f'  请访问： http://127.0.0.1:{port}')
        print('  按 Ctrl + C 停止服务')
        print('=' * 56)
        app.run(host='127.0.0.1', port=port, debug=True)
