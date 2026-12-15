# Time Travel — Cocos Creator 游戏

用 **Cocos Creator 3.8.8** 打开这个 `game/` 文件夹即可在本机运行。界面全部由代码生成，场景里只需要一个挂了 `Game` 脚本的 Canvas。

## 第一次运行（约 5 分钟）

1. **拉代码**
   ```bash
   git clone https://github.com/xingminb/tiktok-time-travel.git
   cd tiktok-time-travel && git checkout claude/image-pipeline
   ```
2. **打开项目**：Cocos Dashboard → 项目 → **添加**（或「打开其他项目」）→ 选 `tiktok-time-travel/game` 文件夹 → 编辑器版本选 3.8.8。
   第一次打开会导入资源，需要一两分钟。
   > 如果 Dashboard 不认这个文件夹：新建一个 **Empty (2D)** 项目，把本仓库 `game/assets/` 里的 `scripts` 和 `resources` 两个文件夹复制进新项目的 `assets/`，后面步骤一样。
3. **设置竖屏分辨率**：菜单 项目 → 项目设置 → 项目数据 → 设计宽度 `720`、设计高度 `1280`，勾选 **适配屏幕宽度**，不勾适配屏幕高度。
4. **建场景**：资源管理器里右键 `assets` → 创建 → 场景，命名 `main`，双击打开。
5. **加 Canvas**：层级管理器右键 → 创建 → UI 组件 → **Canvas**（场景里已有 Canvas 就跳过）。
6. **挂脚本**：选中 Canvas → 属性检查器 → 添加组件 → 搜索 **Game** → 添加。
7. **保存**场景（Cmd+S），点编辑器顶部的 **▶ 预览**，会在浏览器里打开。浏览器预览里可以在顶部选手机机型（比如 iPhone 14）。

## 怎么玩

- 点照片里不属于那个年代的东西：点对了画绿圈并显示小知识，点错了扣一颗心（共 3 颗）。
- 拖动平移，鼠标滚轮或双指缩放，「还原」回到整张图。
- 「提示」会在大概位置画一个黄圈（每关 3 次）。
- 星级：不错不提示 3 星；最多错 1 次、提示 1 次 2 星；其他 1 星。星级存在本地；每次打开游戏都从第一关开始。
- 默认英文，右下角按钮切换 English / Español。所有物品名、小知识和关卡标题都有英文和西班牙文（`python -m ttt validate` 会检查有没有漏翻译）。

`Game` 组件在属性检查器里可以调：每关心数、提示数、最大缩放倍数、是否显示 FPS 调试面板（默认关）。

## 更新关卡

关卡由图片流水线生成，导出到 `assets/resources/levels/`：

```bash
# 在仓库根目录
python -m ttt export --era 1940s --cocos game/assets/resources/levels --include-passing
```

`--include-passing` 会把还没人工审核、但 AI 质检通过的图也导出来，方便试玩；正式发布前去掉它，只导出审核通过的关卡。导出后回到 Cocos 编辑器，资源会自动重新导入。

## 代码结构

```
assets/scripts/Game.ts          Cocos 组件：搭界面、处理触摸、画标记（只负责显示）
assets/scripts/core/            纯游戏逻辑，不依赖引擎，可单独测试
  session.ts                    一关的规则：点击判定、心、提示、输赢、星级
  hitTest.ts                    点击范围（小物品自动放大到手指能点中的大小）
  viewport.ts                   缩放 / 平移的数学
  progress.ts                   本地进度
assets/resources/levels/        导出的关卡（manifest.json + 每关 json + 图片）
tests/                          core 的单元测试
```

不打开编辑器也能检查代码：

```bash
cd game && npm install
npm run check   # 按 Cocos 3.8.8 的 API 做类型检查
npm test        # 跑 core 的单元测试
```
