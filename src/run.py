#!/usr/bin/env python
# -*- coding: utf-8 -*-
import sys
import os

# Forzar unbuffered output para ver los prints inmediatamente
sys.stdout = os.fdopen(sys.stdout.fileno(), 'w', buffering=1)
sys.stderr = os.fdopen(sys.stderr.fileno(), 'w', buffering=1)

from main_v3 import VideoConfigApp
from PyQt5.QtWidgets import QApplication

if __name__ == "__main__":
    print("[RUN] Iniciando aplicación...")
    app = QApplication(sys.argv)
    print("[RUN] QApplication creada")
    window = VideoConfigApp()
    print("[RUN] VideoConfigApp creada")
    window.show()
    print("[RUN] Ventana mostrada, entrando en event loop")
    sys.exit(app.exec_())
