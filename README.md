# Yas Python 版（原神圣遗物扫描导出器，Windows）

原 `yas` 项目的 Python 实现，只保留原神圣遗物扫描导出功能，仅支持 Windows。

## 工作流程

1. 程序用 GDI（`mss`，底层为 `BitBlt`）截取原神窗口的指定矩形区域；
2. 把圣遗物详情面板截图按 `window_info/*.json` 里的坐标裁成 9 块（标题、主词条名/值、4 条副词条、等级、装备者）；
3. 每块做灰度、归一化、裁剪、缩放填充、二值化后喂给 ONNX OCR 模型（`model_training.onnx`）；
4. 解析文本为圣遗物数据，并导出为 mona / mingyu-lab / good / csv 格式；
5. 星级和锁图标不经过 OCR，直接读取单个像素颜色判断。

## 环境要求

- Windows 10/11
- Python 3.9–3.13（onnxruntime 需要有对应版本的 wheel，太新的 Python 可能装不上）
- 以管理员身份运行（游戏以管理员权限运行时，模拟鼠标和截屏也需要管理员权限）
- 游戏窗口为简体中文，且分辨率在支持列表中：
  1280x960、1440x900、1600x900、2100x900、3440x1440，或同宽高比（会自动按比例缩放坐标）

## 准备 OCR 模型

仓库里 `yas_genshin/models/` 目前只有词表 `index_2_word.json`。OCR 需要真实的 `model_training.onnx`（约 4.7MB，ONNX 格式），请从上游仓库 `wormtql/yas` 下载后放到：

```
yas_genshin/models/model_training.onnx
```

也可以用 `--model <路径>` 手动指定。注意上游仓库用 Git LFS 存这个文件，直接 clone 时只有 132 字节的文本指针，需要用 `git lfs pull` 或从 `media.githubusercontent.com` 下载真实文件（大小应为 4,761,632 字节，sha256 以 `89664e17` 开头）。

## Windows 用法（不需要 make）

仓库根目录提供两个批处理脚本，在 cmd 或 PowerShell 里运行即可：

```powershell
# 安装依赖 + 编译检查（只需第一次或依赖变化时运行）
.\build.bat

# 启动扫描
.\run.bat

# 带参数启动
.\run.bat --min-star 5 --format all -o out --verbose
```

- 脚本会自动尝试 `python`，找不到时用 `py` 启动器；也可手动指定：`set PYTHON=py` 后再运行。
- 也可以在终端里直接手动运行：

```powershell
pip install -r requirements.txt
python -m yas_genshin
```

使用步骤：

1. 打开原神，进入背包的圣遗物界面，把列表拉到最上面；
2. 以**管理员身份**打开终端，运行 `run.bat` 或 `python -m yas_genshin`；
3. 扫描过程中鼠标右键可中断，扫描时不要操作鼠标。

如果装有 Git Bash / MSYS2 / mingw 等带 `make` 的环境，也可以用 `Makefile`：

```powershell
make build
make run
make run ARGS="--min-star 5 --format all -o out --verbose"
make clean
```

常用参数：

```powershell
# 只扫描五星圣遗物
python -m yas_genshin --min-star 5

# 只扫描一行（调试用）
python -m yas_genshin --max-row 1 --verbose

# 导出全部格式到指定目录
python -m yas_genshin --format all --output-dir out
```

完整参数：`--format/-f`（mona / mingyu-lab / good / csv / all）、`--output-dir/-o`、`--min-star`、`--min-level`、`--ignore-dup`、`--verbose`、`--number`、`--max-row`、`--scroll-delay`、`--max-wait-switch-item`、`--cloud-wait-switch-item`、`--model`。

## 模块说明

| 文件 | 作用 |
|---|---|
| `win32.py` | 窗口枚举、客户区坐标、鼠标移动/点击/滚轮、按键检测、DPI 感知 |
| `capture.py` | 截屏（mss），返回 RGB numpy 数组 |
| `game_info.py` | 查找原神窗口、分辨率族判断 |
| `window_info.py` | 读取布局 JSON，按分辨率自动缩放坐标 |
| `ocr.py` | 图像预处理 + ONNX 推理 + 解码 |
| `scanner.py` | 点击/翻页控制、裁剪识别、锁图标检测、去重 |
| `artifact.py` | OCR 文本 → 圣遗物结构 |
| `export.py` | mona / mingyu-lab / good / csv 导出 |
| `data.py` | 中文名、套装、部位、各格式映射表 |
| `cli.py` | 命令行参数与主流程 |
