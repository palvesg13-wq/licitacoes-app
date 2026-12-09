Unicode true
SetCompressor /SOLID lzma
!include "MUI2.nsh"

Name "Licita Inteligente"
OutFile "Instalar-Licitacoes.exe"
InstallDir "$LOCALAPPDATA\LicitaInteligente"
!define ANTIGO "$LOCALAPPDATA\Programs\LicitacoesApp"
RequestExecutionLevel user
BrandingText "Licita Inteligente"
!define MUI_ICON "stage\app\app.ico"
!define MUI_UNICON "stage\app\app.ico"
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION AbrirApp
!define MUI_FINISHPAGE_RUN_TEXT "Abrir o app agora"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "PortugueseBR"

Function AbrirApp
  Exec '"$INSTDIR\python\pythonw.exe" "$INSTDIR\app\launcher.pyw"'
FunctionEnd

Function FecharApp
  ; fecha só o Python do próprio app (não mexe em outros programas)
  nsExec::Exec `powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-Process python,pythonw -ErrorAction SilentlyContinue | Where-Object { $$_.Path -like '*LicitacoesApp*' -or $$_.Path -like '*LicitaInteligente*' } | Stop-Process -Force"`
  Pop $0
  Sleep 2000
FunctionEnd

Section "App"
  Call FecharApp
  ; atualização: troca o Python e o código, mantém dados\app.db
  RMDir /r "$INSTDIR\python"
  SetOutPath "$INSTDIR\python"
  File /r "stage\python\*"
  SetOutPath "$INSTDIR\app"
  File /r "stage\app\*"
  ; traz os dados da instalação antiga (pasta Programs\LicitacoesApp), sem apagar a antiga
  IfFileExists "$INSTDIR\app\dados\app.db" +4 0
  IfFileExists "${ANTIGO}\app\dados\*.*" 0 +3
  CreateDirectory "$INSTDIR\app\dados"
  CopyFiles /SILENT "${ANTIGO}\app\dados\*.*" "$INSTDIR\app\dados"
  SetOutPath "$INSTDIR\app"
  Delete "$DESKTOP\Licitações.lnk"
  RMDir /r "$SMPROGRAMS\Licitações"
  CreateShortcut "$DESKTOP\Licita Inteligente.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\app\launcher.pyw"' "$INSTDIR\app\app.ico" 0
  CreateDirectory "$SMPROGRAMS\Licita Inteligente"
  CreateShortcut "$SMPROGRAMS\Licita Inteligente\Licita Inteligente.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\app\launcher.pyw"' "$INSTDIR\app\app.ico" 0
  CreateShortcut "$SMPROGRAMS\Licita Inteligente\Desinstalar.lnk" "$INSTDIR\Desinstalar.exe"
  WriteUninstaller "$INSTDIR\Desinstalar.exe"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\LicitacoesApp"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\LicitaInteligente" "DisplayName" "Licita Inteligente"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\LicitaInteligente" "UninstallString" '"$INSTDIR\Desinstalar.exe"'
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\LicitaInteligente" "DisplayIcon" "$INSTDIR\app\app.ico"
SectionEnd

Section "Uninstall"
  nsExec::Exec `powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-Process python,pythonw -ErrorAction SilentlyContinue | Where-Object { $$_.Path -like '*LicitacoesApp*' -or $$_.Path -like '*LicitaInteligente*' } | Stop-Process -Force"`
  Pop $0
  Sleep 2000
  Delete "$DESKTOP\Licita Inteligente.lnk"
  RMDir /r "$SMPROGRAMS\Licita Inteligente"
  RMDir /r "$INSTDIR\python"
  ; mantém seus dados (app\dados\app.db); apague a pasta manualmente se quiser
  Delete "$INSTDIR\app\*.py"
  Delete "$INSTDIR\app\launcher.pyw"
  Delete "$INSTDIR\Desinstalar.exe"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\LicitaInteligente"
SectionEnd
