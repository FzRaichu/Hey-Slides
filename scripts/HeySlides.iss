#ifndef BundleDir
  #define BundleDir "..\dist\release\HeySlides"
#endif
#ifndef SetupDir
  #define SetupDir "..\dist\release"
#endif
#define AppName "Hey Slides"
#define AppVersion "1.0.0"

[Setup]
AppId={{61C5B68A-04EC-4F99-8B5D-5C0171917848}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion} (Review Candidate)
DefaultDirName={localappdata}\Programs\HeySlides
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#SetupDir}
OutputBaseFilename=HeySlides-Setup
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\HeySlides.exe
CloseApplications=yes

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Hey Slides"; Filename: "{app}\HeySlides.exe"; WorkingDir: "{app}"
Name: "{group}\Third-party licenses"; Filename: "{app}\Licenses"

[Run]
Filename: "{app}\HeySlides.exe"; Description: "Open Hey Slides"; Flags: nowait postinstall skipifsilent
