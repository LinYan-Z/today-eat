# 🍜 今天吃点啥

<a href="http://47.95.142.47:8080/"><img align="right" width="132" src="preview_shots/在线体验二维码.png" alt="手机扫码打开今天吃点啥"></a>

**[在线体验](http://47.95.142.47:8080/)　[直接抽签](http://47.95.142.47:8080/draw)　[食堂菜单](http://47.95.142.47:8080/dishes)　[排行榜](http://47.95.142.47:8080/ranking)**

午饭想吃面，去北山苑吃牛肉拉面，还是去汇百味吃肠铺盖面？在「今天吃点啥」里选好食堂窗口，让转盘帮你挑一道。每次确认的用餐都会记入账单，月底就能看出最常吃的菜和花费最多的窗口。

扫码或点击链接即可抽签。想试试收藏、评价和记账，可以用演示账号 [登录](http://47.95.142.47:8080/login)。账号 `zhangsan`，密码 `123456`。

## 让转盘挑一碗面

1. 打开 **[好评优先](http://47.95.142.47:8080/draw?mode=rating)**，同时勾选「张家川兰州拉面」和「汇小面」两个窗口。
2. 餐次选「午餐」，分类选「中餐」，勾选排除「踩雷」菜品的选项。图中有 **7 道菜**符合条件。
3. 点击转盘中央开始抽签。结果卡会显示菜品、窗口、价格和评分。想换一道就点「再抽一次」。

<p align="center">
  <a href="preview_shots/条件筛选.png"><img src="preview_shots/条件筛选.png" width="67%" alt="好评优先模式，两个面食窗口共有七道菜符合午餐筛选条件"></a>
  <a href="preview_shots/推荐结果.png"><img src="preview_shots/推荐结果.png" width="31%" alt="抽中汇百味汇小面的肠铺盖面，价格 14 元，评分 4.6 分"></a>
</p>

图中抽到的是汇小面的 **肠铺盖面**。登录后点 **「就吃这个」**，[用餐记录](http://47.95.142.47:8080/records) 就会多一顿，当月支出增加 **14 元**。转盘里的「午餐」用于筛选菜品，入账时的餐次由当前时间决定。

## 挑菜、收藏和记账

| 想做什么 | 可以这样试 |
| --- | --- |
| 比较菜价 | 在 [食堂菜单](http://47.95.142.47:8080/dishes) 搜「牛肉」，按价格从低到高排序。点开菜品可看评价，登录后可打分或标记「踩雷」。 |
| 从收藏中抽签 | 在菜品详情页点「收藏」，再到转盘选择 [我的收藏](http://47.95.142.47:8080/draw?mode=fav)，只从收藏过的菜品里抽。 |
| 查看榜单 | [好评榜](http://47.95.142.47:8080/ranking) 按平均分排名，菜品至少要有两条评价才能上榜。热门榜看用餐次数，窗口榜看窗口平均分。 |
| 补记与查账 | 在「用餐记录」点「补录一顿」，搜索菜品并选好餐次。打开 [月账单](http://47.95.142.47:8080/bill) 切换月份，查看每日支出、餐次和窗口分布。 |

<p align="center">
  <a href="preview_shots/食堂菜单.png"><img width="49%" src="preview_shots/食堂菜单.png" alt="搜索牛肉并按价格升序排列的六道菜"></a>
  <a href="preview_shots/月账单.png"><img width="49%" src="preview_shots/月账单.png" alt="月账单示例，19 顿共 105.40 元，含每日趋势、窗口和餐次分布"></a>
</p>

<details>
<summary>查看更多截图 · 我的收藏、好评榜、用餐记录和手机端抽签</summary>

<p align="center">
  <a href="preview_shots/我的收藏.png"><img width="49%" src="preview_shots/我的收藏.png" alt="收藏夹中的菜品和取消收藏入口"></a>
  <a href="preview_shots/好评榜.png"><img width="49%" src="preview_shots/好评榜.png" alt="好评榜展示菜品、所属窗口、评分和评价数"></a>
</p>

[查看用餐记录截图](preview_shots/用餐记录.png)　[查看手机端转盘](preview_shots/手机抽签.png)　[查看首页](preview_shots/首页.png)

</details>

## 技术实现

**Flask** 负责页面路由和 JSON 接口，**Jinja2** 渲染页面，浏览器用原生 **JavaScript** 和 `fetch` 加载数据、绘制转盘与图表。**SQLite** 用六张表保存用户、窗口、菜品、收藏、评价和用餐记录。

登录用户可以上传菜品和图片。管理员还可以维护食堂窗口、删除其他用户的评价。

| 操作 | 实现方式 | 相关代码 |
| --- | --- | --- |
| 抽签 | `POST /api/draw` 先筛选再抽取。随机模式下每道菜机会相同。好评优先模式以平均分的 2.5 次方为权重，暂无评分时按 3 分计算。 | [后端](app.py)　[转盘](templates/draw.html) |
| 记账 | `POST /api/records` 保存菜品、餐次和当时的价格。以后修改菜单价格，已有记录仍按记账时的金额统计。 | [用餐记录](templates/records.html) |
| 汇总 | `GET /api/bill` 按用户和月份汇总支出，计算与上月的变化，并为没有消费的日期补零。 | [账单图表](templates/bill.html) |

[系统架构图](figures/fig_system_architecture.png)　[数据库表与示例数据](init_db.py)　[公共脚本](static/js/app.js)　[页面样式](static/css/style.css)

## 在本地运行

在项目根目录打开 PowerShell。以下步骤已在 Windows 和 Python 3.13.2 上验证，依赖版本见 [requirements.txt](requirements.txt)。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .\today_eat.db)) {
    .\.venv\Scripts\python.exe init_db.py
}
.\.venv\Scripts\python.exe app.py
```

打开终端显示的地址，通常为 [http://127.0.0.1:5000](http://127.0.0.1:5000)。按 `Ctrl+C` 停止服务。以后启动只需运行最后一行。

**已有数据库时请跳过初始化。** 单独重跑 `init_db.py` 会清空旧表并重建示例数据。

首次初始化会生成 23 个窗口和 103 道菜，可以用上方演示账号登录。示例菜品用 Emoji 占位，菜单内容和图片会与演示站有所不同。
