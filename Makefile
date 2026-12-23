PYTHON ?= python
ARGS ?=

.PHONY: all build install run clean

all: build

# 安装依赖
install:
	$(PYTHON) -m pip install -r requirements.txt

# 编译（字节码编译检查 + 模块导入检查）
build: install
	$(PYTHON) -m compileall -q yas_genshin
	$(PYTHON) -c "from yas_genshin.cli import build_parser; build_parser(); print('build ok')"

# 启动扫描（额外参数用 ARGS 传入，例如 make run ARGS="--min-star 5 --verbose"）
run:
	$(PYTHON) -m yas_genshin $(ARGS)

clean:
	$(PYTHON) -c "import pathlib, shutil; [shutil.rmtree(p, ignore_errors=True) for p in pathlib.Path('.').rglob('__pycache__')]"
