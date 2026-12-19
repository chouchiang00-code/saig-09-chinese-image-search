# 照见 · 中文图片检索

[SQLite 数据库版启动与数据说明](DATABASE.md)

**SAIG #09 · 基于 v1.0.2 的独立开源版**　|　Python 3.12　|　本机离线运行　|　[MIT](LICENSE)

用一句中文描述在本机图库中检索图片。Chinese-CLIP 编码图像和文本，归一化后按余弦相似度与可选中文标注联合排序。支持无标注图片、时间和点位筛选、前五选择、人工复核与本机导出。

## 快速启动

在 Windows x64 上安装 Python 3.12，在仓库目录打开 PowerShell。首次准备需要获取依赖和模型。已有权重可直接放到 `models/` 或按下文设置环境变量，跳过下载命令。

```powershell
py -3.12 prepare_models.py --download
.\install.cmd
.\start.cmd
```

如使用 uv，可将第一行换为 `uv run --no-project --python 3.12 prepare_models.py --download`。安装脚本创建独立的 `.venv`，验证文件哈希并检查模型加载。重复执行下载命令会复用校验通过的文件，遇到校验失败将保留原文件并报错。

日常使用只需 `.\start.cmd`。程序只监听本机，默认打开 [http://127.0.0.1:8009](http://127.0.0.1:8009/)。端口占用时查看终端打印的实际地址，也可以运行 `.\start.cmd --port 0`。按 Ctrl+C 停止服务。

## 使用方法
1. 首次启动可从空图库开始。点击 **导入图片**，选择获得授权的 JPG、PNG 或静态 WebP。单张限 12 MB、2400 万像素。
2. 填写时间、点位和授权依据。模型就绪时中文描述可留空，新图在本机编码并立即加入索引。
3. 输入场景描述，或附加点位和时间，例如「东门下午三点后经过的汽车」。仅给时刻时默认取所选图库最近一天，可用日期选择器精确限定。
4. 先筛选后排序。点击图片复核内容，按需选择前五张并导出原图与校验清单。匹配不足时返回实际数量。

## 图库与索引

- `SAIG09_MODEL_DIR` 指向同时包含 `model_quantized.onnx` 和 `vocab.txt` 的目录。模型不可用时界面标明降级，只支持文字描述检索，`--check` 返回非零。
- `SAIG09_RUNTIME` 默认指向 `runtime/`，其中 `uploads/` 保存导入图片，`local.db` 保存导入信息、向量和复核记录，`thumbs/` 与 `exports/` 保存缩略图及导出包。请按授权期限妥善保管。
- 可选的 `SAIG_DATA_ROOT/09_COCO_CN/` 支持本地 `index.csv`、`all_20341.csv`、`captions_zh.csv` 和配对图片，字段见 [core.py](core.py)。此类图片的时间和点位为模拟值。请逐图核实许可。
- 可选图库按内容摘要分批写入 `runtime/vectors.sqlite3`，重启时续建。可通过 `SAIG09_INDEX` 更换索引路径，或以 `--no-build` 跳过批量建库。保留现场时段限制，2026 年 12 月 18、19 日当地 17:50 后暂停批量建库。
- 相似度用于排序，无法证明图片内容或人物身份。单张入库检索成功也不能证明大规模图库的前五命中率。

## 离线部署

在相同平台、架构和 Python 版本的联网环境中运行 `py -3.12 -m pip download -r requirements.txt -d wheels`，按[模型来源与校验值](THIRD_PARTY.md) 准备模型。将源码、`wheels/` 与 `models/` 放到装好 Python 3.12 的目标机器，执行 `.\install.cmd --offline` 和 `.\start.cmd`。图片、索引和运行记录都只保存在本机，使用时无需联网。

也可用已有的 Python 3.12 环境安装 `requirements.txt` 后运行 `python server.py --check` 和 `python server.py --open`。公开源码不依赖比赛原始数据，不提供第三方权重、样例图片、测评答案或本机缓存。

## 自测

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

7 项测试覆盖空库、筛选顺序、时间边界、点位冲突与复核范围。使用临时目录和合成元数据。 这些测试仅验证程序逻辑。使用授权图片另外验证模型推理、准确率和耗时。

## 数据边界

仅处理已获授权的图片。结果供人工复核，不做人脸识别、身份比对或自动处置。请勿把图片、导出文件、模型或运行记录提交到仓库。原创代码采用 [MIT 许可证](LICENSE)，第三方材料见 [来源说明](THIRD_PARTY.md)。

## 本机数据库检查

启动后自动创建 `runtime/local.db`。准备好上述运行环境后，在仓库根目录运行 `python check_database.py`，用临时库检查业务读写和 SQLite 完整性。测试不会写入正式数据目录。
