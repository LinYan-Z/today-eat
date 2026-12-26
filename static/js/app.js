/* =========================================================
   今天吃点啥 —— 前端通用脚本
   说明：全部使用原生 JavaScript + fetch(Ajax)，无第三方框架依赖
   包含：接口封装、提示框、菜品渲染、纯 SVG 图表、抽签转盘
   ========================================================= */

/* ---------------- 1. 接口封装 ---------------- */
async function api(url, options = {}) {
    const opts = Object.assign({
        method: 'GET',
        headers: { 'Content-Type': 'application/json' }
    }, options);
    try {
        const res = await fetch(url, opts);
        if (res.status === 401) {
            toast('请先登录后再操作', 'err');
            setTimeout(() => { location.href = '/login?next=' + encodeURIComponent(location.pathname); }, 900);
            return null;
        }
        return await res.json();
    } catch (e) {
        toast('网络异常，请稍后重试', 'err');
        console.error(e);
        return null;
    }
}

const post = (url, body) => api(url, { method: 'POST', body: JSON.stringify(body) });
const put = (url, body) => api(url, { method: 'PUT', body: JSON.stringify(body) });
const del = (url) => api(url, { method: 'DELETE' });

/* ---------------- 2. 提示框 ---------------- */
function toast(msg, type = '') {
    let box = document.querySelector('.toast-box');
    if (!box) {
        box = document.createElement('div');
        box.className = 'toast-box';
        document.body.appendChild(box);
    }
    const el = document.createElement('div');
    el.className = 'toast ' + type;
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => {
        el.style.transition = 'opacity .3s, transform .3s';
        el.style.opacity = '0';
        el.style.transform = 'translateY(-12px)';
        setTimeout(() => el.remove(), 300);
    }, 2000);
}

/* ---------------- 3. 工具函数 ---------------- */
function esc(str) {
    if (str === null || str === undefined) return '';
    return String(str).replace(/[&<>"']/g, c => (
        { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
}

function price(n) { return '¥' + Number(n || 0).toFixed(2); }

function starsHTML(rating) {
    const r = Math.round(Number(rating) || 0);
    let html = '';
    for (let i = 1; i <= 5; i++) html += `<span class="${i <= r ? '' : 'off'}">★</span>`;
    return `<span class="stars">${html}</span>`;
}

/** 菜品图：有图显示图，无图显示渐变底色 + emoji 占位 */
function dishImage(dish, cls = '') {
    if (dish.image_url) {
        // 兼容两种格式：完整路径（/static/...）或纯文件名（xxx.png）
        const url = dish.image_url.startsWith('/')
            ? dish.image_url
            : `/static/images/dishes/${dish.image_url}`;
        return `<img src="${esc(url)}" alt="${esc(dish.name)}"
                     class="d-img ${cls}" onerror="this.style.display='none'">`;
    }
    return `<span style="font-size:inherit">${esc(dish.emoji || '🍚')}</span>`;
}

/** 判断是否为「踩雷菜」：暂无直接字段时用低分近似提示 */
function tagsHTML(tags) {
    if (!tags) return '';
    return String(tags).split(',').filter(Boolean).slice(0, 3)
        .map((t, i) => `<span class="tag ${['', 'green', 'blue'][i % 3]}">${esc(t)}</span>`)
        .join(' ');
}

/* ---------------- 4. 菜品卡片渲染 ---------------- */
function dishCard(dish) {
    const rating = dish.review_count
        ? `<span class="rating">★ ${dish.avg_rating}<span class="gray"> (${dish.review_count})</span></span>`
        : `<span class="rating gray">暂无评价</span>`;
    return `
    <a class="dish-card" href="/dish/${dish.id}">
        <div class="dish-img">${dishImage(dish)}
            <span class="dish-price">¥${Number(dish.price).toFixed(1)}</span>
        </div>
        <div class="dish-body">
            <div class="dish-name">${esc(dish.name)}</div>
            <div class="dish-sub">${esc((dish.canteen_location ? dish.canteen_location + ' · ' : '') + (dish.canteen_name || ''))}</div>
            <div>${tagsHTML(dish.tags)}</div>
            <div class="dish-meta">${rating}<span style="font-size:12px;color:var(--text3)">${dish.calories || 0} 千卡</span></div>
        </div>
    </a>`;
}

function renderDishes(list, selector = '#dishGrid') {
    const box = document.querySelector(selector);
    if (!box) return;
    if (!list || list.length === 0) {
        box.innerHTML = `<div class="empty"><div class="e-icon">🍽️</div>
            <p>没有找到符合条件的菜品</p></div>`;
        return;
    }
    box.innerHTML = `<div class="grid-dish">${list.map(dishCard).join('')}</div>`;
}

/* ---------------- 5. 纯 SVG 图表（不依赖任何图表库，离线可用） ---------------- */
const PALETTE = ['#FFF7E6', '#FFE9C0'];   // 奶油金双色交替：仿"红包抽奖"大转盘的浅金扇区

/** 将极坐标转为直角坐标（0 度指向正上方） */
function polar(cx, cy, r, deg) {
    const rad = (deg - 90) * Math.PI / 180;
    return [cx + r * Math.cos(rad), cy + r * Math.sin(rad)];
}

/** 环形图（占比分布） */
function donutChart(data, opts = {}) {
    const size = opts.size || 220, r = size / 2 - 8, ri = r * 0.6;
    const cx = size / 2, cy = size / 2;
    const total = data.reduce((s, d) => s + d.total, 0);
    if (!total) return '<div class="empty"><p>暂无数据</p></div>';

    let paths = '';
    if (data.length === 1) {
        // 单一数据：画整圈
        paths = `<circle cx="${cx}" cy="${cy}" r="${(r + ri) / 2}" fill="none"
                   stroke="${PALETTE[0]}" stroke-width="${r - ri}" />`;
    } else {
        let start = 0;
        data.forEach((d, i) => {
            const sweep = d.total / total * 360;
            const [x1, y1] = polar(cx, cy, r, start);
            const [x2, y2] = polar(cx, cy, r, start + sweep);
            const [x3, y3] = polar(cx, cy, ri, start + sweep);
            const [x4, y4] = polar(cx, cy, ri, start);
            const large = sweep > 180 ? 1 : 0;
            paths += `<path d="M${x1} ${y1} A${r} ${r} 0 ${large} 1 ${x2} ${y2}
                        L${x3} ${y3} A${ri} ${ri} 0 ${large} 0 ${x4} ${y4} Z"
                        fill="${PALETTE[i % PALETTE.length]}" opacity=".92"/>`;
            start += sweep;
        });
    }
    const legend = data.map((d, i) =>
        `<span class="lg"><i style="background:${PALETTE[i % PALETTE.length]}"></i>
         ${esc(d.name)} ${price(d.total)} (${(d.total / total * 100).toFixed(0)}%)</span>`).join('');

    return `<div class="chart-box" style="text-align:center">
        <svg class="chart" viewBox="0 0 ${size} ${size}" width="${size}" height="${size}">
            ${paths}
            <text x="${cx}" y="${cy - 6}" text-anchor="middle" font-size="21" font-weight="600" fill="#1F2329">${price(total)}</text>
            <text x="${cx}" y="${cy + 15}" text-anchor="middle" font-size="12" fill="#9CA3AF">合计</text>
        </svg>
        <div class="chart-legend">${legend}</div>
    </div>`;
}

/** 折线图（消费趋势） */
function lineChart(data, opts = {}) {
    const w = Math.max(620, data.length * 22), h = opts.height || 240;
    const padL = 46, padR = 16, padT = 18, padB = 34;
    const iw = w - padL - padR, ih = h - padT - padB;
    const vals = data.map(d => d.total);
    const max = Math.max(...vals, 1) * 1.15;

    const xAt = i => padL + (data.length === 1 ? iw / 2 : iw * i / (data.length - 1));
    const yAt = v => padT + ih - (v / max) * ih;
    const pts = vals.map((v, i) => [xAt(i), yAt(v)]);
    const polyline = pts.map(p => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ');
    const area = `M${padL},${padT + ih} L` + pts.map(p => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' L') +
                 ` L${padL + iw},${padT + ih} Z`;

    // 网格线 + Y 轴刻度
    let grid = '';
    for (let i = 0; i <= 4; i++) {
        const v = max * i / 4, y = yAt(v);
        grid += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${padL + iw}" y2="${y.toFixed(1)}" stroke="#EDEFF2" stroke-width="1"/>
                 <text x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="#9CA3AF">${v.toFixed(0)}</text>`;
    }
    // X 轴标签（每隔 n 天显示，避免拥挤）
    const step = Math.ceil(data.length / 12) || 1;
    let labels = '';
    data.forEach((d, i) => {
        if (i % step === 0 || i === data.length - 1) {
            labels += `<text x="${xAt(i).toFixed(1)}" y="${h - 12}" text-anchor="middle" font-size="11" fill="#9CA3AF">${d.day.slice(8)}</text>`;
        }
    });
    const dots = pts.map((p, i) =>
        `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="3.2" fill="#fff" stroke="#FF7A45" stroke-width="2">
           <title>${data[i].day} ${price(vals[i])}</title></circle>`).join('');

    return `<div class="chart-box">
        <svg class="chart" viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid meet" style="width:100%;height:${h}px">
            <defs><linearGradient id="lg1" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stop-color="#FF9A5B" stop-opacity=".34"/>
                <stop offset="100%" stop-color="#FF9A5B" stop-opacity="0"/>
            </linearGradient></defs>
            ${grid}
            <path d="${area}" fill="url(#lg1)"/>
            <polyline points="${polyline}" fill="none" stroke="#FF7A45" stroke-width="2.4"
                      stroke-linejoin="round" stroke-linecap="round"/>
            ${dots}${labels}
        </svg>
    </div>`;
}

/** 横向条形图 */
function barChart(data, opts = {}) {
    if (!data.length) return '<div class="empty"><p>暂无数据</p></div>';
    const rowH = 38, w = 620, padL = 84, padR = 76;
    const h = data.length * rowH + 10;
    const max = Math.max(...data.map(d => d.value), 1);
    let rows = '';
    data.forEach((d, i) => {
        const y = i * rowH + 10;
        const bw = (w - padL - padR) * (d.value / max);
        rows += `
        <text x="${padL - 10}" y="${y + 18}" text-anchor="end" font-size="12.5" fill="#1F2329">${esc(d.name)}</text>
        <rect x="${padL}" y="${y + 5}" width="${w - padL - padR}" height="15" rx="7.5" fill="#F2F3F5"/>
        <rect x="${padL}" y="${y + 5}" width="${Math.max(bw, 4)}" height="15" rx="7.5" fill="${PALETTE[i % PALETTE.length]}"/>
        <text x="${w - padR + 10}" y="${y + 18}" font-size="12.5" fill="#6B7280">${opts.fmt ? opts.fmt(d.value) : d.value}</text>`;
    });
    return `<div class="chart-box">
        <svg class="chart" viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid meet" style="width:100%;height:${h}px">${rows}</svg>
    </div>`;
}

/* ---------------- 6. 抽签转盘 ---------------- */
/**
 * 构建转盘 DOM
 * @param {HTMLElement} wheelEl 转盘容器
 * @param {Array} items         转盘上的菜品
 * @returns {Function} rotateTo(index) 旋转到指定下标
 */
function buildWheel(wheelEl, items) {
    const n = items.length;
    const per = 360 / n;

    // 用 conic-gradient 绘制等分扇形，比 skew 方案更稳定
    // 从 -per/2 起画，使第 0 块的中线正对 12 点方向（指针位置）
    const stops = items.map((d, i) =>
        `${PALETTE[i % PALETTE.length]} ${(i * per).toFixed(2)}deg ${((i + 1) * per).toFixed(2)}deg`
    ).join(', ');
    wheelEl.style.background = `conic-gradient(from ${(-per / 2).toFixed(2)}deg, ${stops})`;

    // 文字排版（方案C 定稿）：整词沿扇区半径排布，统一「从轮边读向圆心」，
    // 词头贴红轮边、词身向圆心延伸（外圈面积大，长名字更放得开）
    const cfg = n <= 6 ? { fs: 14, len: 7 }
              : n <= 9 ? { fs: 13, len: 7 }
              : n <= 13 ? { fs: 12, len: 8 }
              :            { fs: 11, len: 8 };
    // 响应式：小屏转盘按比例缩小字号与半径
    const scale = Math.min(Math.max((wheelEl.offsetWidth || 360) / 360, 0.75), 1.1);
    const fs = Math.max(10, Math.round(cfg.fs * scale));
    const rimR = Math.round(159 * scale);   // 词头起点：红轮边(167px)内侧留 8px
    const mw = Math.round((cfg.len * fs + 8) * scale);   // 标签最大宽度

    let html = '';
    items.forEach((d, i) => {
        const mid = i * per;
        const boundary = mid - per / 2;                 // 该扇区前缘 → 画分隔线
        html += `<div class="wheel-divider" style="transform:rotate(${boundary}deg)"></div>`;
        let name = d.name || '';
        if (name.length > cfg.len) name = name.slice(0, cfg.len - 1) + '…';
        // 文字中心半径：词头贴轮边，词身向圆心延伸（按实际字数动态内收）
        const w = name.length * fs;
        const rc = Math.max(rimR - w / 2, rimR * 0.55);
        const rad = mid * Math.PI / 180;
        const x = 50 + (rc / 360) * 100 * Math.sin(rad);
        const y = 50 - (rc / 360) * 100 * Math.cos(rad);
        // 统一 rot = mid + 90：任意角度都「从轮边读向圆心」，参考图同款方向
        const rot = mid + 90;
        html += `<span class="wheel-label" style="left:${x.toFixed(2)}%;top:${y.toFixed(2)}%;font-size:${fs}px;max-width:${mw}px;transform:translate(-50%,-50%) rotate(${rot}deg)">${esc(name)}</span>`;
    });
    wheelEl.innerHTML = html;
    wheelEl.dataset.count = n;
    wheelEl.style.transform = 'rotate(0deg)';

    // 金色灯珠：挂在转盘外框上的静态装饰（不随转盘转动），仿抽奖大转盘跑马灯
    const wrap = wheelEl.parentElement;
    if (wrap && wrap.classList.contains('wheel-wrap')) {
        let dots = wrap.querySelector('.wheel-dots');
        if (!dots) {
            dots = document.createElement('div');
            dots.className = 'wheel-dots';
            wrap.appendChild(dots);
        }
        const rd = Math.round(173 * scale);          // 灯珠半径（落在红色轮边正中）
        dots.innerHTML = '';
        for (let i = 0; i < 12; i++) {
            const s = document.createElement('span');
            s.style.transform = `rotate(${(360 / 12) * i}deg) translateY(-${rd}px)`;
            dots.appendChild(s);
        }
    }

    let base = 0;
    /** 旋转到指定下标，使其停在正上方指针处 */
    function rotateTo(index) {
        const per = 360 / Number(wheelEl.dataset.count);
        const target = -(index * per);          // 目标角度（0 度在正上方）
        const delta = ((target - base) % 360 + 360) % 360;
        base += 360 * 5 + delta;                // 多转 5 圈，动画更有仪式感
        wheelEl.style.transform = `rotate(${base}deg)`;
    }
    return rotateTo;
}

/* ---------------- 6.5 食堂窗口多选筛选器 ----------------
   挂载到指定容器，按「北山苑 3F / 汇百味 2F」分组展示：
   - 食堂组名前可整体勾选（= 选该食堂全部窗口）
   - 单个窗口可勾选，支持跨食堂多选
   - 「全部窗口」一键全选；全选或不选时视为不过滤
   返回 { get, reset }：get() 返回选中的窗口 id 串（不过滤时返回 ''）
   presetIds：可选，初始选中的窗口 id 数组（用于排行榜跳转等外部入口） */
async function initCanteenPicker(mountId, onChange, presetIds) {
    const mount = document.getElementById(mountId);
    if (!mount) return { get: () => '', reset: () => {} };
    const res = await api('/api/canteens');
    const data = (res && res.code === 0) ? res.data : [];
    const groups = {};
    data.forEach(c => {
        const g = `${c.location} ${c.floor}`;
        (groups[g] = groups[g] || []).push(c);
    });

    mount.classList.add('cp-wrap');
    mount.innerHTML = `
        <button type="button" class="cp-toggle">全部窗口</button>
        <div class="cp-panel">
            <label class="cp-opt cp-all"><input type="checkbox" data-cp="all"> 全部窗口</label>
            ${Object.entries(groups).map(([g, cs]) => `
                <div class="cp-group">
                    <label class="cp-opt cp-gname"><input type="checkbox" data-cp="g" data-g="${esc(g)}"> ${esc(g)} · 全选</label>
                    ${cs.map(c => `<label class="cp-opt cp-item"><input type="checkbox" value="${c.id}" data-g="${esc(g)}"> ${esc(c.name)}<span>${c.dish_count || 0}道</span></label>`).join('')}
                </div>`).join('')}
        </div>`;
    const toggle = mount.querySelector('.cp-toggle');
    const panel = mount.querySelector('.cp-panel');
    const allBox = panel.querySelector('input[data-cp="all"]');
    const gBoxes = [...panel.querySelectorAll('input[data-cp="g"]')];
    const boxes = () => [...panel.querySelectorAll('input[value]')];

    function refresh() {
        const checked = boxes().filter(b => b.checked);
        gBoxes.forEach(gb => {
            const set = boxes().filter(b => b.dataset.g === gb.dataset.g);
            const n = set.filter(b => b.checked).length;
            gb.checked = n === set.length && n > 0;
            gb.indeterminate = n > 0 && n < set.length;
        });
        allBox.checked = checked.length === boxes().length && boxes().length > 0;
        allBox.indeterminate = checked.length > 0 && checked.length < boxes().length;
        let text = '全部窗口';
        if (checked.length > 0 && checked.length < boxes().length) {
            const gFull = gBoxes.filter(gb => gb.checked).map(gb => gb.dataset.g.split(' ')[0]);
            if (gFull.length === 2) text = '两大食堂';
            else if (gFull.length === 1 && checked.length === boxes().filter(b => b.dataset.g === gFull[0]).length) {
                text = gFull[0];
            } else {
                const names = checked.map(b => b.closest('.cp-item').textContent.replace(/\d+道$/, '').trim());
                text = names.slice(0, 2).join('、') + (names.length > 2 ? ` 等${names.length}个` : '');
            }
        }
        toggle.textContent = text;
    }

    panel.addEventListener('change', e => {
        const t = e.target;
        if (t === allBox) boxes().forEach(b => { b.checked = allBox.checked; });
        else if (t.dataset.cp === 'g')
            boxes().forEach(b => { if (b.dataset.g === t.dataset.g) b.checked = t.checked; });
        refresh();
        if (onChange) onChange();
    });
    toggle.addEventListener('click', e => {
        e.stopPropagation();
        panel.classList.toggle('open');
    });
    document.addEventListener('click', e => {
        if (!mount.contains(e.target)) panel.classList.remove('open');
    });
    // 预设选中（外部入口指定窗口，如排行榜跳转）
    if (Array.isArray(presetIds) && presetIds.length) {
        boxes().forEach(b => { if (presetIds.includes(b.value)) b.checked = true; });
    }
    refresh();
    return {
        get: () => {
            const checked = boxes().filter(b => b.checked);
            return (checked.length > 0 && checked.length < boxes().length)
                ? checked.map(b => b.value).join(',') : '';
        },
        reset: () => { boxes().forEach(b => { b.checked = false; }); refresh(); }
    };
}

/* ---------------- 7. 页面初始化 ---------------- */
document.addEventListener('DOMContentLoaded', () => {
    // 导航栏高亮
    const path = location.pathname;
    document.querySelectorAll('.nav-links a').forEach(a => {
        const href = a.getAttribute('href');
        if (href === '/' ? path === '/' : path.startsWith(href)) {
            a.classList.add('active');
        }
    });
});
