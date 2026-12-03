# Third-party software in the Windows distribution

- **Qt 6.8.3, including Qt Multimedia**. Qt libraries are provided under LGPLv3. The executable loads the libraries and Qt plugins separately from the `_internal` directory. Compatible replacement libraries and plugins can be installed in that directory. [Qt source code and third-party license files](https://download.qt.io/official_releases/qt/6.8/6.8.3/single/)
- **PySide6 and Shiboken6 6.8.3**. The Python bindings and runtime are provided under LGPLv3. The binding DLLs and modules are in the `_internal` directory. [Qt for Python source code](https://code.qt.io/cgit/pyside/pyside-setup.git/tree/?h=v6.8.3)
- **FFmpeg 7.1**. The Qt media plugin uses LGPL FFmpeg libraries in `_internal`. [FFmpeg 7.1 source code and license files](https://github.com/FFmpeg/FFmpeg/tree/n7.1) · [Qt Multimedia FFmpeg integration](https://doc.qt.io/qt-6.8/qtmultimedia-index.html#ffmpeg-platform-backend)
- **Python 3.12.10**. See the included Python license. [Python source code](https://www.python.org/downloads/release/python-31210/)
- **Pillow 13.0.0**. See the included Pillow license file. [Pillow source code and dependency notices](https://github.com/python-pillow/Pillow/tree/13.0.0)
- **PyInstaller 6.19.0**. See the included license and bootloader exception. [PyInstaller source code](https://github.com/pyinstaller/pyinstaller/tree/v6.19.0)
- **OpenSSL 3.0.16**. Bundled by the Windows CPython distribution. See the included Apache License 2.0 text. [OpenSSL source code](https://github.com/openssl/openssl/tree/openssl-3.0.16)
