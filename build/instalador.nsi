Unicode true
SetCompressor /SOLID lzma
!include "MUI2.nsh"

Name "Licitações - Intermediação"
OutFile "Instalar-Licitacoes.exe"
InstallDir "$LOCALAPPDATA\Programs\LicitacoesApp"
RequestExecutionLevel user
BrandingText "Licitações - Intermediação"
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

Section "App"
  ; atualização: troca o Python e o código, mantém dados\app.db
  RMDir /r "$INSTDIR\python"
  SetOutPath "$INSTDIR\python"
  File /r "stage\python\*"
  SetOutPath "$INSTDIR\app"
  File /r "stage\app\*"
  SetOutPath "$INSTDIR\app"
  CreateShortcut "$DESKTOP\Licitações.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\app\launcher.pyw"' "$INSTDIR\app\app.ico" 0
  CreateDirectory "$SMPROGRAMS\Licitações"
  CreateShortcut "$SMPROGRAMS\Licitações\Licitações.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\app\launcher.pyw"' "$INSTDIR\app\app.ico" 0
  CreateShortcut "$SMPROGRAMS\Licitações\Desinstalar.lnk" "$INSTDIR\Desinstalar.exe"
  WriteUninstaller "$INSTDIR\Desinstalar.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\LicitacoesApp" "DisplayName" "Licitações - Intermediação"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\LicitacoesApp" "UninstallString" '"$INSTDIR\Desinstalar.exe"'
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\LicitacoesApp" "DisplayIcon" "$INSTDIR\app\app.ico"
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\Licitações.lnk"
  RMDir /r "$SMPROGRAMS\Licitações"
  RMDir /r "$INSTDIR\python"
  ; mantém seus dados (app\dados\app.db); apague a pasta manualmente se quiser
  Delete "$INSTDIR\app\*.py"
  Delete "$INSTDIR\app\launcher.pyw"
  Delete "$INSTDIR\Desinstalar.exe"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\LicitacoesApp"
SectionEnd
