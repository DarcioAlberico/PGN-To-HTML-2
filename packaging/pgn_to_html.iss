; Instalador do PGN -> Livro de Xadrez (Inno Setup 6).
; Gerar: python tools/build_installer.py (gera o executavel antes, se preciso, e chama o ISCC).
;
; Instala por usuario (sem pedir administrador; a tela inicial deixa escolher "todos os
; usuarios"), com atalho no menu Iniciar, atalho opcional na area de trabalho, o programa em
; "Abrir com" dos arquivos .pgn (sem virar o programa padrao) e desinstalador.
; Atualizar: o mesmo AppId; a pasta _internal antiga sai antes, para nao sobrar arquivo de
; versao anterior (o executavel muda de conteudo de uma versao para outra).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\PGN-To-HTML"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist\instalador"
#endif
; Os testes de instalacao (tests/test_instalador_real.py) trocam identificador, nome, ProgID
; e compressao, para nao mexer no programa que o usuario ja tenha instalado.
#ifndef AppIdGuid
  #define AppIdGuid "FEC907B7-AD74-4294-A27C-77783601759C"
#endif
#ifndef AppName
  #define AppName "PGN → Livro de Xadrez"
#endif
#ifndef ProgId
  #define ProgId "PGNToHTML.pgn"
#endif
#ifndef Compression
  #define Compression "lzma2/max"
#endif
#define AppExe "PGN-To-HTML.exe"
; Icones (tools/make_icons.py): o do programa ja vai dentro do executavel; o dos .pgn fica junto.
#define FileIcon "_internal\PGN_To_HTML_2\icons\arquivo-pgn.ico"

[Setup]
AppId={{{#AppIdGuid}}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
DefaultDirName={autopf}\PGN-To-HTML
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=PGN-To-HTML-{#AppVersion}-instalador
Compression={#Compression}
SolidCompression=yes
WizardStyle=modern
LicenseFile={#SourceDir}\_internal\LICENSE
UninstallDisplayIcon={app}\{#AppExe}
SetupIconFile={#SourceDir}\_internal\PGN_To_HTML_2\icons\programa.ico
UninstallDisplayName={#AppName}
CloseApplications=yes
ChangesAssociations=yes

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "openwith"; Description: "Incluir em ""Abrir com"" dos arquivos .pgn (não troca o programa padrão)"; GroupDescription: "Arquivos:"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; "Abrir com": um ProgID proprio e a lista OpenWithProgids da extensao. O programa padrao
; dos .pgn (ChessBase, por exemplo) continua o mesmo.
Root: HKA; Subkey: "Software\Classes\{#ProgId}"; ValueType: string; ValueName: ""; ValueData: "Partida PGN ({#AppName})"; Flags: uninsdeletekey; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\{#ProgId}\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: """{app}\{#FileIcon}"",0"; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\{#ProgId}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\.pgn\OpenWithProgids"; ValueType: string; ValueName: "{#ProgId}"; ValueData: ""; Flags: uninsdeletevalue; Tasks: openwith

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
