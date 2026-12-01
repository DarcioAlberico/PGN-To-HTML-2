# -*- coding: utf-8 -*-
"""Saída reproduzível (RNF-05): mesma entrada, mesmos bytes.

DOCX e EPUB são arquivos zip, e cada entrada guarda a hora em que foi
gravada. Sem data de geração no documento, as datas do zip são o que
resta de variável. freeze_zip_timestamps fixa essas datas e mantém a ordem
e a compressão (o "mimetype" do EPUB precisa continuar primeiro e sem
compressão).
"""
import datetime
import os
import zipfile

FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)
FIXED_DATETIME = datetime.datetime(2000, 1, 1)


def freeze_zip_timestamps(path):
    with zipfile.ZipFile(path) as source:
        entries = [(info, source.read(info.filename)) for info in source.infolist()]
    temporary = path + ".tmp"
    with zipfile.ZipFile(temporary, "w") as target:
        for info, data in entries:
            frozen = zipfile.ZipInfo(info.filename, date_time=FIXED_ZIP_TIME)
            frozen.compress_type = info.compress_type
            frozen.external_attr = info.external_attr
            frozen.create_system = 0  # igual em Windows e Unix
            target.writestr(frozen, data)
    os.replace(temporary, path)
