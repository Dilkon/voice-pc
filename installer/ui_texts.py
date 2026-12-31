"""Мастер установки на двух языках.

MSI не умеет менять язык на ходу, поэтому надписи окон — это свойства [L_…]. На первом шаге (LanguageDlg)
в них копируются русские (RU_…) или украинские (UK_…) тексты из ui_texts.json, и следующие окна
открываются уже на выбранном языке. Сообщения об ошибках приходят от службы Windows Installer, которая
этих свойств не видит, поэтому в них сразу оба языка (error_texts.json). Тексты стандартных окон взяты из WiX 3.14 (WixUI_ru-ru, WixUI_uk-UA)."""
import json
import re
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

TEXTS = Path(__file__).with_name("ui_texts.json")
ERRORS = Path(__file__).with_name("error_texts.json")
FONT = re.compile(r"^\{\\\w+\}")  # шрифт остаётся в окне, в свойство не попадает
# Текст галочки «Запустить» окно WiX берёт прямо из этого свойства.
DIRECT = {"LaunchApp": "WIXUI_EXITDIALOGOPTIONALCHECKBOXTEXT"}


def generate(folder: Path) -> tuple[Path, Path]:
    """→ (wxl с заменой надписей WiX на свойства, wxs со свойствами и их переключением)."""
    texts = json.loads(TEXTS.read_text(encoding="utf-8"))
    strings, props, rows = [], [], []
    order = 0
    for key, (ru, uk) in texts.items():
        if key.endswith("Tooltip"):  # во всплывающих подсказках свойства не раскрываются
            both = f"{ru} / {uk}".replace("&", "")
            strings.append(f'  <String Id="{key}">{escape(both)}</String>')
            continue
        font = FONT.match(ru)
        value = {"RU": ru, "UK": uk}
        for p, t in value.items():
            value[p] = FONT.sub("", t).replace("[ProductName]", "Voice PC")
            assert "[" not in value[p], (key, "свойства внутри свойств Windows Installer не раскрывает")
        target = DIRECT.get(key, "L_" + key)
        strings.append(f'  <String Id="{key}">{escape((font.group() if font else "") + "[L_" + key + "]")}</String>')
        props.append(f"    <Property Id={quoteattr(target)} Value={quoteattr(value['RU'])} />")
        order += 1
        for p, code in (("RU", "ru"), ("UK", "uk")):
            props.append(f"    <Property Id={quoteattr(p + '_' + key)} Value={quoteattr(value[p])} />")
            for button in ("Next", "Cancel"):
                rows.append(f'      <Publish Dialog="LanguageDlg" Control="{button}" Property="{target}" '
                            f'Value="[{p}_{key}]" Order="{order}">APPLANG = "{code}"</Publish>')
    # Окно подготовки появляется до выбора языка.
    strings = [s for s in strings if 'Id="PrepareDlg' not in s] + [
        '  <String Id="PrepareDlg_Title">Voice PC</String>',
        '  <String Id="PrepareDlgTitle">{\\WixUI_Font_Bigger}Voice PC</String>',
        '  <String Id="PrepareDlgDescription">Подготовка к установке… / Підготовка до інсталяції…</String>',
        '  <String Id="UITextVolumeCostVolume">Диск</String>',
        '  <String Id="UITextVolumeCostSize">Размер / Розмір</String>',
        '  <String Id="UITextVolumeCostRequired">Требуется / Потрібно</String>',
        '  <String Id="UITextVolumeCostDifference">Разница / Різниця</String>']
    remaining = "Осталось / Залишилося: {[1] мин/хв }{[2] с}"
    strings.append(f'  <String Id="UITextTimeRemaining">{remaining}</String>')
    errors = ['      <Error Id="2">Предупреждение / Попередження [1]. </Error>', f'      <Error Id="16">{remaining}</Error>']
    for key, (ru, uk) in json.loads(ERRORS.read_text(encoding="utf-8")).items():
        errors.append(f'      <Error Id="{key[5:]}">{escape(ru)}&#13;&#10;&#13;&#10;{escape(uk)}</Error>')
    wxl, wxs = folder / "ui_texts.wxl", folder / "UiTexts.wxs"
    wxl.write_text('<?xml version="1.0" encoding="utf-8"?>\n<WixLocalization Culture="ru-ru" '
                   'xmlns="http://schemas.microsoft.com/wix/2006/localization">\n' + "\n".join(strings)
                   + "\n</WixLocalization>\n", encoding="utf-8")
    wxs.write_text('<?xml version="1.0" encoding="utf-8"?>\n<Wix xmlns="http://schemas.microsoft.com/wix/2006/wi">\n'
                   "  <Fragment>\n" + "\n".join(props) + '\n    <UI Id="UiTexts">\n' + "\n".join(rows + errors)
                   + "\n    </UI>\n  </Fragment>\n</Wix>\n", encoding="utf-8")
    return wxl, wxs


def enlarge_errors(db):
    """В окно ошибки должны поместиться тексты на двух языках."""
    for q in ("UPDATE `Dialog` SET `Width`=340, `Height`=200 WHERE `Dialog`='ErrorDlg'",
              "UPDATE `Control` SET `Width`=275, `Height`=152 WHERE `Dialog_`='ErrorDlg' AND `Control`='ErrorText'",
              "UPDATE `Control` SET `Y`=175 WHERE `Dialog_`='ErrorDlg' AND `Type`='PushButton'"):
        db.OpenView(q).Execute(None)
    # Ошибки прав доступа из дополнения WixUtil: оно есть только с русским текстом.
    for n, uk in ((25520, "Не вдалося створити дескриптор безпеки для [3]\\[4], системна помилка: [2]"),
                  (25521, "Не вдалося встановити дескриптор безпеки для об’єкта [3], системна помилка: [2]"),
                  (25522, "Невідомий тип об’єкта [3], системна помилка: [2]")):
        v = db.OpenView(f"SELECT `Message` FROM `Error` WHERE `Error`={n}")
        v.Execute(None)
        text = v.Fetch().GetString(1) + "\r\n\r\n" + uk
        v.Close()
        db.OpenView(f"UPDATE `Error` SET `Message`='{text}' WHERE `Error`={n}").Execute(None)


def static_progress(db):
    """Названия действий (ActionText) Windows Installer пишет на языке пакета — вместо них своя надпись."""
    db.OpenView("DELETE FROM `EventMapping` WHERE `Event`='ActionText'").Execute(None)
    db.OpenView("UPDATE `Control` SET `Text`='[L_ProgressState]' "
                "WHERE `Dialog_`='ProgressDlg' AND `Control`='ActionText'").Execute(None)
