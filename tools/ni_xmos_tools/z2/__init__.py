"""Werkzeuge rund um den NI Traktor Kontrol Z2 (XMOS XS1, Firmware-Update per DFU).

Module:
  image    Aufbau und Pruefsummen des XMOS-Update-Images (reine Funktionen, plattformunabhaengig)
  dfu      DFU-Ablauf ueber NIs Treiber, unabhaengig vom Transport (testbar mit einem Fake-Geraet)
  usbdesc  Zerlegen von USB-Deskriptoren (reine Funktionen)
  winio    Windows-Transport (kernel32 DeviceIoControl, Registry) - nur unter Windows importierbar
"""

__version__ = "0.2.0"
