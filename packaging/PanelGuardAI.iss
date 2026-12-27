#define AppName "Panel Guard AI"
#ifndef AppVersion
  #define AppVersion "0.1.1"
#endif
#define AppPublisher "Panel Guard AI"
#define AppExeName "PanelGuardAI.exe"

[Setup]
AppId={{E1C0A0D7-51AA-4F1E-AE0C-6D0D1E5A7C91}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\Panel Guard AI
; Keep the destination page enabled so users can choose C:, D: or another writable folder.
DisableDirPage=no
UsePreviousAppDir=yes
DirExistsWarning=no
AllowUNCPath=no
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
OutputDir=..\release
OutputBaseFilename=PanelGuardAI-Setup-{#AppVersion}
UninstallDisplayIcon={app}\{#AppExeName}
Compression=lzma2
SolidCompression=no
DiskSpanning=yes
DiskSliceSize=1500000000
WizardStyle=modern
WizardResizable=yes
WizardSizePercent=110
SetupLogging=yes
ArchitecturesInstallIn64BitMode=x64
MinVersion=10.0
DisableProgramGroupPage=yes
ShowLanguageDialog=no
; Inno Setup's modern wizard provides a native animated progress bar during file extraction.
CloseApplications=yes
RestartApplications=no
Uninstallable=yes

[Messages]
WelcomeLabel2=Install Panel Guard AI to inspect electrical control-panel photographs, read labels and review inspection reports. This setup keeps your inspection records in your Windows user profile.
SelectDirLabel3=Choose the folder where Panel Guard AI should be installed, then click Next.
SelectDirBrowseLabel=Choose the installation folder:
PreparingDesc=Setup is preparing to install Panel Guard AI on your computer.
InstallingLabel=Please wait while Setup installs Panel Guard AI. The progress bar shows the installation status.
FinishedHeadingLabel=Panel Guard AI is ready to use
FinishedLabel=Setup has finished installing Panel Guard AI on your computer. Click Finish to close Setup, or keep Launch Panel Guard AI selected to open it now.

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\PanelGuardAI\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Panel Guard AI"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\Panel Guard AI"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch Panel Guard AI"; Flags: nowait postinstall skipifsilent
