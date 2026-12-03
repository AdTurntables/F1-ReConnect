; Re:Connect F1 - Windows-Setup (Inno Setup 6.3 oder neuer)
;
; Baut aus dist_win\ReConnect-F1-Installer.exe und dist_win\ReEdit.exe (installer\build_programs.py) das Setup
;   release\F1-ReConnect-<Version>-Windows-Setup.exe
; Aufruf ueber installer\build_windows.ps1 (oder: ISCC.exe installer\windows\ReConnect-F1.iss).
;
; - Installation nur fuer den eigenen Benutzer, keine Adminrechte (PrivilegesRequired=lowest,
;   {autopf} = %LOCALAPPDATA%\Programs).
; - Startmenue-Ordner "Re-Connect F1" mit "Re-Connect F1 Installer" und "Re-Edit" (Dateinamen duerfen unter Windows
;   keinen Doppelpunkt enthalten), optional Desktop-Verknuepfungen.
; - Die Deinstallation entfernt nur die installierten Programmdateien. Dokumente\ReConnect-F1 (erzeugte Firmware,
;   Re:Edit-Stand) und Dokumente\ReConnect-F1-Backup (Backups) bleiben immer erhalten.
; - Die Programme enthalten keine Firmware von Native Instruments.

#ifndef AppVersion
  #define AppVersion "1.0 Beta 1"
#endif
#ifndef AppVersionTag
  #define AppVersionTag "1.0.0-beta1"
#endif
#ifndef AppVersionNum
  #define AppVersionNum "1.0.0.1"
#endif
#define Root AddBackslash(SourcePath) + "..\.."
#define Dist Root + "\dist_win"
#define Texts Dist + "\setup"
#define AppUrl "https://github.com/AdTurntables/F1-ReConnect"

[Setup]
; AppId nie aendern: daran erkennt Windows spaetere Versionen (Update statt zweiter Installation)
AppId={{E28C5713-48F8-4BF7-81E8-E6C9BB392B7D}
AppName=Re:Connect F1
AppVersion={#AppVersion}
AppVerName=Re:Connect F1 {#AppVersion}
AppPublisher=AdTurntables
AppPublisherURL={#AppUrl}
AppSupportURL={#AppUrl}/issues
AppUpdatesURL={#AppUrl}/releases
AppCopyright=MIT License
VersionInfoVersion={#AppVersionNum}
VersionInfoProductName=Re:Connect F1
VersionInfoProductTextVersion={#AppVersion}
VersionInfoDescription=Re:Connect F1 Setup
DefaultDirName={autopf}\Re-Connect F1
DefaultGroupName=Re-Connect F1
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=6.3
OutputDir={#Root}\release
OutputBaseFilename=F1-ReConnect-{#AppVersionTag}-Windows-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=auto
UninstallDisplayName=Re:Connect F1
UninstallDisplayIcon={app}\ReConnect-F1-Installer.exe
CloseApplications=yes
#if FileExists(Texts + "\installer.ico")
SetupIconFile={#Texts}\installer.ico
#endif

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"; LicenseFile: "{#Texts}\license_de.txt"
Name: "en"; MessagesFile: "compiler:Default.isl"; LicenseFile: "{#Texts}\license_en.txt"

[CustomMessages]
de.StartInstaller=Re-Connect F1 Installer jetzt starten
en.StartInstaller=Start Re-Connect F1 Installer now
de.ReadMe=LIES MICH
en.ReadMe=READ ME

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#Dist}\ReConnect-F1-Installer.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Dist}\ReEdit.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Texts}\LIES MICH - READ ME.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Texts}\LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Texts}\THIRD_PARTY_NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Texts}\licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion

[Icons]
Name: "{group}\Re-Connect F1 Installer"; Filename: "{app}\ReConnect-F1-Installer.exe"; Comment: "Re:Connect F1 {#AppVersion}"
Name: "{group}\Re-Edit"; Filename: "{app}\ReEdit.exe"; Comment: "Re:Edit - MIDI editor for Re:Connect F1"
Name: "{group}\{cm:ReadMe}"; Filename: "{app}\LIES MICH - READ ME.txt"
Name: "{group}\{cm:UninstallProgram,Re-Connect F1}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Re-Connect F1 Installer"; Filename: "{app}\ReConnect-F1-Installer.exe"; Tasks: desktopicon
Name: "{autodesktop}\Re-Edit"; Filename: "{app}\ReEdit.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ReConnect-F1-Installer.exe"; Description: "{cm:StartInstaller}"; Flags: nowait postinstall skipifsilent

; Kein [UninstallDelete]: entfernt wird nur, was das Setup selbst installiert hat. Dokumente\ReConnect-F1,
; Dokumente\ReConnect-F1-Backup und das Re:Edit-Fensterprofil (%LOCALAPPDATA%\ReEdit) bleiben erhalten.
