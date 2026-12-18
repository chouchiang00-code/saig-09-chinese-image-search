# 模型、依赖与数据来源

[MIT 许可证](LICENSE) 仅适用于本仓库的原创代码和文档。第三方权重、依赖包、图片和数据仍适用各自的许可条件。仓库不附带这些文件。下载和使用前请核实上游条款。

## Chinese-CLIP ViT-B/16

- [OFA-Sys 代码](https://github.com/OFA-Sys/Chinese-CLIP) 使用 [MIT 许可](https://github.com/OFA-Sys/Chinese-CLIP/blob/master/MIT-LICENSE.txt)。[原始模型](https://huggingface.co/OFA-Sys/chinese-clip-vit-base-patch16/tree/36e679e65c2a2fead755ae21162091293ad37834) 与 [Xenova 量化 ONNX 版本](https://huggingface.co/Xenova/chinese-clip-vit-base-patch16/tree/f26904860903e70e050b8f48255e5f48401816e9) 由各自发布者提供。代码许可证不代表权重和词表的再分发授权。
- 将量化版本中的 `onnx/model_quantized.onnx` 和 `vocab.txt` 放入同一个 `models/` 目录，保留上游文件字节。

| 文件 | SHA-256 |
| --- | --- |
| `model_quantized.onnx` | `a2c2849329eafb24100acec5a9421a39f8cb445296444c5c98855b69e5e7a751` |
| `vocab.txt` | `45bbac6b341c319adc98a532532882e91a9cefc0329aa57bac9ae761c27b291c` |

可选的 COCO-CN 描述和 COCO 图片需要独立取得使用许可。不同图片可能限制商业使用、演绎或再发布，请查验具体来源。

## Python 依赖

安装版本见 [requirements.txt](requirements.txt)。[ONNX Runtime](https://github.com/microsoft/onnxruntime) 提供本机推理，[NumPy](https://numpy.org/) 处理矩阵，[Pillow](https://python-pillow.org/) 解码图片。下载器只按 [prepare_models.py](prepare_models.py) 中指定的地址获取文件，并核对 SHA-256。
