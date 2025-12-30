import globalVariables


def default_voice():
    if globalVariables.tesseract_language == "deu":
        return "en-US-Wavenet-D"
    if globalVariables.tesseract_language == "fra":
        return "en-US-Wavenet-D"
    else:
        return "en-US-Wavenet-D"
