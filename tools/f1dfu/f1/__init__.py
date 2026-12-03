"""Werkzeuge fuer den NI Traktor Kontrol F1 (MK1, XMOS XS1-L, 1 Kern, NI-FW 0x000B), Firmware-Update per DFU.

F1-Fassung von tools/ni_xmos_tools/z2 (Z2-Projekt). Module:
  image    Aufbau, Pruefsummen und F1-Pruefungen des XMOS-Update-Images (reine Funktionen)
  known    Whitelist bekannter Image-Hashes (Original fest + known_images.json)
  dfu      DFU-Ablauf ueber NIs Treiber kf1usb, unabhaengig vom Transport (testbar mit einem Fake-Geraet)
  winio    Windows-Transport (kernel32 DeviceIoControl, Registry) - nur unter Windows importierbar
"""

__version__ = "0.1.0"
