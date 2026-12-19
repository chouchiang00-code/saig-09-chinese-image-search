"""使用临时目录检验本项目 SQLite 读写。按 README 准备依赖及所需权重后单独运行。"""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import sqlite3


def check(tmp):
    os.environ["SAIG_DATA_ROOT"] = str(tmp)
    import base64
    from io import BytesIO
    from PIL import Image
    buf=BytesIO()
    Image.new("RGB",(128,128),(0,75,170)).save(buf,format="PNG")
    encoded=base64.b64encode(buf.getvalue()).decode("ascii")
    os.environ.update(SAIG09_RUNTIME=str(tmp), SAIG09_INDEX=str(tmp/"vectors.sqlite3"))
    import server
    server.initialize()
    item=server.upload(dict(bytes=encoded,caption="蓝色测试图",cam="测试点",stamp="2026-01-01T10:00",
                            source="AI 生成图",license="纯色合成测试",agreed=True))["item"]
    server.review(dict(id=item["id"],q="蓝色",status="相关"))
    server.initialize()
    assert server.engine.rev[("蓝色",item["id"])]=="相关"
    with closing(sqlite3.connect((tmp / "local.db").as_uri()+"?mode=ro",uri=True)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert db.execute("PRAGMA foreign_key_check").fetchone() is None


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("请勿使用 Python 优化模式执行检查。")
    with TemporaryDirectory() as directory:
        check(Path(directory))
    print("SQLite 09 临时库读写、重读和完整性检查通过")
