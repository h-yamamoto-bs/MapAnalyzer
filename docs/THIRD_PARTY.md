# サードパーティーについて

配布するUIには、React、Fluent UI、Fluent UI System Icons、Zustand、Three.jsと関連依存ライブラリのコードが含まれます。[配布時のライセンス表示](licenses/ui-notices.txt)と[バージョン一覧](../src/ui/package-lock.json)を参照してください。npmパッケージにライセンスファイルのないものには、[Fluent UI System Icons](https://github.com/microsoft/fluentui-system-icons/blob/main/LICENSE)と[Embla Carousel](https://github.com/davidjerleke/embla-carousel/blob/master/LICENSE)の原文を収録しています。

Pythonの実行ライブラリは配布ZIPに同梱せず、起動時にインストールします。[Web用の依存一覧](../src/requirements.txt)と各パッケージの配布情報を参照してください。

| 用途 | 主な依存部品 |
| --- | --- |
| 数値と画像 | [NumPy](https://numpy.org/)、[OpenCV](https://opencv.org/)、[Pillow](https://python-pillow.org/) |
| PDF | [pypdfium2 と PDFium](https://github.com/pypdfium2-team/pypdfium2) |
| REST API | [FastAPI](https://fastapi.tiangolo.com/)、[Pydantic](https://docs.pydantic.dev/)、[Uvicorn](https://www.uvicorn.org/)、[python-multipart](https://github.com/Kludex/python-multipart) |
| 水理計算 | [swmm-toolkit](https://github.com/pyswmm/swmm-python)、[EPA SWMM](https://www.epa.gov/water-research/storm-water-management-model-swmm) |
| 端末内の文字検索 | macOSの[PyObjC Vision](https://pypi.org/project/pyobjc-framework-Vision/)とApple Vision、または別途導入した[Tesseract](https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage.html) |
| 任意のネイティブ画面 | [pywebview](https://pywebview.flowrl.com/) |

実装時の参考資料は[OpenCVの細線化と画像処理](https://docs.opencv.org/4.x/df/d2d/group__ximgproc.html)、[OpenCV Intelligent Scissors](https://docs.opencv.org/4.x/df/d6b/classcv_1_1segmentation_1_1IntelligentScissorsMB.html)と[EPA SWMM 5.2利用者マニュアル](https://www.epa.gov/system/files/documents/2022-04/swmm-users-manual-version-5.2.pdf)です。ライブラリの採用は提供元による本アプリの認定を意味しません。

試験図面はリポジトリの生成スクリプトによる架空の配置です。実工場の図面や写真は含まれません。
