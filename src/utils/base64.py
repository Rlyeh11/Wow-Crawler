"""
Base64 encode / decode
移植自 https://tbc.60cj.com/js/webtoolkit.base64.js

与标准 base64 的区别：
- 自定义 _keyStr（与标准 base64 相同）
- UTF-8 编解码逻辑与 JS 的 charCodeAt/fromCharCode 严格对齐
- 补齐字符用 '='（与标准相同）

注意：Python 标准库 base64 在 bytes 层面操作，而这个实现
在 JS 字符层面操作，结果可能与 base64.b64encode 不一致
（尤其是遇到 BMP 以外的字符时）。
"""

import re


class Base64:
    _keyStr = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/="

    @classmethod
    def encode(cls, input_str: str) -> str:
        """Base64 编码，与 JS Base64.encode 完全一致"""
        output = []

        utf8_codes = cls._utf8_encode(input_str)
        i = 0
        n = len(utf8_codes)

        while i < n:
            chr1 = utf8_codes[i]
            i += 1
            chr2 = utf8_codes[i] if i < n else None
            i += 1 if chr2 is not None else 0
            chr3 = utf8_codes[i] if i < n else None
            i += 1 if chr3 is not None else 0

            c2 = chr2 if chr2 is not None else 0
            c3 = chr3 if chr3 is not None else 0

            enc1 = chr1 >> 2
            enc2 = ((chr1 & 3) << 4) | (c2 >> 4)
            enc3 = ((c2 & 15) << 2) | (c3 >> 6)
            enc4 = c3 & 63

            if chr2 is None:
                enc3 = 64
                enc4 = 64
            elif chr3 is None:
                enc4 = 64

            output.append(cls._keyStr[enc1])
            output.append(cls._keyStr[enc2])
            output.append(cls._keyStr[enc3])
            output.append(cls._keyStr[enc4])

        return "".join(output)

    @classmethod
    def decode(cls, input_str: str) -> str:
        """Base64 解码，与 JS Base64.decode 完全一致"""
        input_str = re.sub(r"[^A-Za-z0-9\+\/\=]", "", input_str)

        output_codes = []
        i = 0
        n = len(input_str)

        while i < n:
            enc1 = cls._keyStr.index(input_str[i])
            i += 1
            enc2 = cls._keyStr.index(input_str[i]) if i < n else 0
            i += 1
            enc3 = cls._keyStr.index(input_str[i]) if i < n else 0
            i += 1
            enc4 = cls._keyStr.index(input_str[i]) if i < n else 0
            i += 1

            chr1 = (enc1 << 2) | (enc2 >> 4)
            chr2 = ((enc2 & 15) << 4) | (enc3 >> 2)
            chr3 = ((enc3 & 3) << 6) | enc4

            output_codes.append(chr1)
            if enc3 != 64:
                output_codes.append(chr2)
            if enc4 != 64:
                output_codes.append(chr3)

        return cls._utf8_decode(output_codes)

    @classmethod
    def _utf8_encode(cls, string: str) -> list[int]:
        """
        JS 风格的 UTF-8 编码。
        将字符串转为 UTF-8 字节码数组（每个元素 0-255），
        与 JS charCodeAt 逐字节的结果一致。
        """
        string = string.replace("\r\n", "\n")
        result = []
        for ch in string:
            c = ord(ch)
            if c < 128:
                result.append(c)
            elif c < 2048:
                result.append((c >> 6) | 192)
                result.append((c & 63) | 128)
            else:
                result.append((c >> 12) | 224)
                result.append(((c >> 6) & 63) | 128)
                result.append((c & 63) | 128)
        return result

    @classmethod
    def _utf8_decode(cls, codes: list[int]) -> str:
        """
        JS 风格的 UTF-8 解码。
        将 UTF-8 字节码数组还原为字符串，
        与 JS fromCharCode 逐字拼接的结果一致。
        """
        chars = []
        i = 0
        n = len(codes)
        while i < n:
            c = codes[i]
            if c < 128:
                chars.append(chr(c))
                i += 1
            elif 192 <= c < 224:
                c2 = codes[i + 1] if i + 1 < n else 0
                chars.append(chr(((c & 31) << 6) | (c2 & 63)))
                i += 2
            else:
                c2 = codes[i + 1] if i + 1 < n else 0
                c3 = codes[i + 2] if i + 2 < n else 0
                chars.append(chr(((c & 15) << 12) | ((c2 & 63) << 6) | (c3 & 63)))
                i += 3
        return "".join(chars)
