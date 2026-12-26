# DrawIO 图示生成报告

> 任务：为课程设计项目「今天吃点啥」（校园点餐推荐系统，Flask + SQLite3）绘制系统架构图。
> 依据文件：`app.py`、`init_db.py`、`templates/*.html`、`static/`、`requirements.txt`。

## 图示清单

| 文件 | 类型 | 来源依据 | 用途 | 状态 |
| --- | --- | --- | --- | --- |
| `figures/fig_system_architecture.drawio` | 系统架构图（DrawIO 源文件） | app.py 路由/接口 + init_db.py 表结构 + templates/static | 可在 draw.io 中二次编辑 | 已生成 |
| `figures/fig_system_architecture.svg` | 矢量图 | 同上 | 浏览器查看、无损缩放 | 已生成 |
| `figures/fig_system_architecture.png` | 位图（1600×1280） | 同上 | 插入 Word / PDF 报告 | 已生成 |

## 未生成图示及原因

- 本任务仅要求「系统架构图」一张；不涉及数学建模赛题的子问题拆解，故无需技术路线图、子问题求解流程图、数据处理流程图等。
- 数据型图表（折线/柱状/分布图）不属于本阶段（DrawIO 非数据图）职责，且本系统由「月账单」等页面在前端动态渲染，故不重复生成。

## 架构图内容概要（三层 + 横切）

1. **表现层（前端·浏览器）**：11 个功能页面（首页/抽签/菜单/详情/记录/月账单/排行榜/收藏/个人中心/登录注册/管理后台）与静态资源（HTML 模板、style.css、app.js、菜品图片），通过 fetch/AJAX 与后端交互。
2. **应用层（Flask app.py）**：页面路由、9 组 RESTful API（认证、抽签推荐、菜品浏览、记录、账单、排行、收藏、评论避雷、管理端 CRUD）、公共工具/中间件（登录/管理员校验、图片上传、筛选器、餐次判断）。
3. **数据层（存储）**：SQLite3 数据库 6 张表（users / canteens / dishes / meal_logs / reviews / favorites，外键+级联删除+索引）与本地文件存储 `static/images/dishes`。
4. **贯穿各层**：Session 会话、密码哈希、SQL 参数化防注入、外键级联、图片上传校验、HTML 禁用缓存。

## 导出与自检记录

- 本机未安装 `drawio` / `draw.io` 命令行工具，无法用 drawio CLI 直接导出 PDF。
- 采用「手写 SVG + Edge 无头浏览器渲染 PNG」方案导出位图（窗口高度需比画布高约 100px 以避免底部被裁）。
- 自检结果：
  - `.drawio` 文件非空，XML 合法（lxml 校验通过，根节点 `mxfile`）。
  - `.png` 尺寸 1600×1280，无节点重叠、箭头不穿越核心节点。
  - 三层与横切条的颜色、边框、字号风格一致；文字语言为中文。

建议导出 PDF 命令（在装有 draw.io 桌面的机器上执行）：

```bash
drawio --export --format pdf --crop \
  --output figures/fig_system_architecture.pdf \
  figures/fig_system_architecture.drawio
```

## 给论文阶段的嵌入建议

- 建议放在课程设计报告「系统设计 / 总体设计」章节，caption 示例：**图3-1 「今天吃点啥」系统总体架构图**。
- 插入 Word 优先用 PNG（分辨率足够）；需要无损缩放用 SVG；需要再编辑用 `.drawio`。
