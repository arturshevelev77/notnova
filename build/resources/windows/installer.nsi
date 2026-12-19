; NotNova Browser — установщик для Windows (NSIS)
; Сборка: makensis /DSTAGE_DIR=<папка с распакованной сборкой> /DVERSION=1.27.1b installer.nsi

!ifndef VERSION
  !define VERSION "1.27.1b"
!endif
!ifndef STAGE_DIR
  !define STAGE_DIR "stage"
!endif
!ifndef OUT_FILE
  !define OUT_FILE "NotNova-setup.exe"
!endif

!define APP_NAME "NotNova"
!define APP_EXE "notnova.exe"
!define APP_PUBLISHER "NotNova"
!define APP_REG_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\NotNova"

Unicode true
Name "${APP_NAME} ${VERSION}"
OutFile "${OUT_FILE}"
InstallDir "$LOCALAPPDATA\Programs\NotNova"
InstallDirRegKey HKCU "Software\NotNova" "InstallDir"
RequestExecutionLevel user
SetCompressor /SOLID lzma
ShowInstDetails show
BrandingText "NotNova ${VERSION}"

VIProductVersion "1.27.1.0"
VIAddVersionKey "ProductName" "${APP_NAME}"
VIAddVersionKey "FileDescription" "NotNova Browser — установщик"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "Based on Zen Browser (MPL 2.0)"

!include "MUI2.nsh"

!define MUI_ICON "${STAGE_DIR}\notnova.ico"
!define MUI_UNICON "${STAGE_DIR}\notnova.ico"
!define MUI_ABORTWARNING

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Запустить NotNova"
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "Russian"
!insertmacro MUI_LANGUAGE "English"

Section "NotNova" SecMain
  SetOutPath "$INSTDIR"
  File /r "${STAGE_DIR}\*.*"

  CreateDirectory "$SMPROGRAMS\NotNova"
  CreateShortCut "$SMPROGRAMS\NotNova\NotNova.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0
  CreateShortCut "$DESKTOP\NotNova.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0

  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "Software\NotNova" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${APP_REG_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "${APP_REG_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${APP_REG_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKCU "${APP_REG_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
  WriteRegStr HKCU "${APP_REG_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${APP_REG_KEY}" "UninstallString" "$\"$INSTDIR\uninstall.exe$\""
  WriteRegDWORD HKCU "${APP_REG_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${APP_REG_KEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\NotNova.lnk"
  Delete "$SMPROGRAMS\NotNova\NotNova.lnk"
  RMDir "$SMPROGRAMS\NotNova"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "${APP_REG_KEY}"
  DeleteRegKey HKCU "Software\NotNova"
SectionEnd
