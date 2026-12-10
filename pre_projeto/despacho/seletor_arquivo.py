"""Seletor de CSV usando a janela nativa do Windows."""

import ctypes
from ctypes import wintypes
from pathlib import Path


class DialogoArquivo(ctypes.Structure):
    _fields_ = [
        ("lStructSize", wintypes.DWORD), ("hwndOwner", wintypes.HWND), ("hInstance", wintypes.HINSTANCE),
        ("lpstrFilter", wintypes.LPCWSTR), ("lpstrCustomFilter", wintypes.LPWSTR), ("nMaxCustFilter", wintypes.DWORD),
        ("nFilterIndex", wintypes.DWORD), ("lpstrFile", wintypes.LPWSTR), ("nMaxFile", wintypes.DWORD),
        ("lpstrFileTitle", wintypes.LPWSTR), ("nMaxFileTitle", wintypes.DWORD),
        ("lpstrInitialDir", wintypes.LPCWSTR), ("lpstrTitle", wintypes.LPCWSTR), ("Flags", wintypes.DWORD),
        ("nFileOffset", wintypes.WORD), ("nFileExtension", wintypes.WORD), ("lpstrDefExt", wintypes.LPCWSTR),
        ("lCustData", wintypes.LPARAM), ("lpfnHook", wintypes.LPVOID), ("lpTemplateName", wintypes.LPCWSTR),
        ("pvReserved", wintypes.LPVOID), ("dwReserved", wintypes.DWORD), ("FlagsEx", wintypes.DWORD),
    ]


def selecionar_csv(pasta, janela):
    biblioteca = ctypes.WinDLL("comdlg32")
    abrir = biblioteca.GetOpenFileNameW
    abrir.argtypes = [ctypes.POINTER(DialogoArquivo)]
    abrir.restype = wintypes.BOOL
    codigo_erro = biblioteca.CommDlgExtendedError
    codigo_erro.restype = wintypes.DWORD

    nome = ctypes.create_unicode_buffer(32768)
    dialogo = DialogoArquivo(
        lStructSize=ctypes.sizeof(DialogoArquivo), hwndOwner=janela,
        lpstrFilter="Bases de ocorrências (*.csv, *.csv.gz)\0*.csv;*.csv.gz\0Todos os arquivos\0*.*\0\0",
        nFilterIndex=1, lpstrFile=ctypes.cast(nome, wintypes.LPWSTR), nMaxFile=len(nome),
        lpstrInitialDir=str(pasta), lpstrTitle="Escolher base de ocorrências",
        Flags=0x80000 | 0x1000 | 0x800 | 0x8,  # Explorer, arquivo e pasta existentes, diretório preservado.
    )
    if abrir(ctypes.byref(dialogo)):
        return Path(nome.value)
    erro = codigo_erro()
    if erro:
        raise OSError(f"O seletor de arquivos retornou o código {erro}.")
    return None
