import globalVariables
import isQuestWindowOpen
import pytesseract
from PIL import Image
import lookForTesseract
import cleanText
import re
import cv2  # Import OpenCV for image processing
import numpy as np # Import numpy for image array handling

# Import the dynamic region finder from edgeTTSEngine
from edgeTTSEngine import get_quest_box_region

def ocr_detection_and_cleaup():
    if not isQuestWindowOpen.is_image_on_screen():
        print("[OCRDetectionAndCleanup] Quest window not open.")
        globalVariables.text_ocr = "" # Clear previous text if window is closed
        globalVariables.title_ocr = "" # Clear previous title if window is closed
        return False

    # Dynamically detect the region for OCR (NumPy array)
    body_img, title_img = get_quest_box_region() # Call get_quest_box_region only ONCE

    if body_img is None:
        print("[OCRDetectionAndCleanup] No quest body found.")
        globalVariables.text_ocr = ""
        globalVariables.title_ocr = ""
        return False

    # --- Process Title Image ---
    if title_img is not None and title_img.size > 0:
        print("[OCRDetectionAndCleanup] Title image found. Processing...")
        # Save the original color title image for debugging
        cv2.imwrite("debug_title_crop_raw_from_ocr_detection.png", title_img)

        # Convert to grayscale
        gray_title = cv2.cvtColor(title_img, cv2.COLOR_BGR2GRAY)

        # Apply binary thresholding (ADJUSTED THRESHOLD VALUE)
        # For light text on a dark background:
        # Lowering the threshold value makes more of the darker pixels become black (background)
        # and lighter pixels become white (text).
        _, thresh_title = cv2.threshold(gray_title, 100, 255, cv2.THRESH_BINARY_INV) # Changed from 200 to 100

        # Optional: Add morphological operations to clean up noise or thicken text
        # If text is still broken or too thin:
        # kernel = np.ones((1,1), np.uint8) # Small kernel
        # thresh_title = cv2.dilate(thresh_title, kernel, iterations=1) # Dilate to thicken text
        # If too much background noise:
        # kernel_erode = np.ones((1,1), np.uint8)
        # thresh_title = cv2.erode(thresh_title, kernel_erode, iterations=1) # Erode to remove small noise


        # Save the processed title image for debugging
        cv2.imwrite("debug_title_crop_processed_from_ocr_detection.png", thresh_title)
        print("[OCRDetectionAndCleanup] Debug title images saved.")

        # Perform OCR on the processed title image
        raw_title = pytesseract.image_to_string(thresh_title, config='--psm 7') # psm 7 for single text line
        globalVariables.title_ocr = raw_title.strip()
        print(f"[OCRDetectionAndCleanup] Raw title OCR: {repr(globalVariables.title_ocr)}")
    else:
        globalVariables.title_ocr = ""
        print("[OCRDetectionAndCleanup] No valid title image found (title_img was None or empty).")

    # Convert NumPy body region to PIL Image for pytesseract
    quest_pil = Image.fromarray(body_img)

    globalVariables.tesseract_language = lookForTesseract.load_tesseract_lang() or "eng"
    raw_text = pytesseract.image_to_string(quest_pil, lang=globalVariables.tesseract_language)
    cleaned = cleanText.clear(raw_text)

    def smart_paragraph_formatting(text):
        lines = [line.strip() for line in text.splitlines()]
        paragraphs = []
        buffer = []

        for line in lines:
            if not line:
                if buffer:
                    paragraphs.append(' '.join(buffer))
                    buffer = []
                continue

            if buffer:
                prev = buffer[-1]
                # Check for new paragraphs starting with a capital letter or quote after an ending quote
                if re.match(r'^[A-Z“]', line) and prev.endswith(('"', "'", '!”', '?”')):
                    paragraphs.append(' '.join(buffer))
                    buffer = [line]
                    continue

            buffer.append(line)

        if buffer:
            paragraphs.append(' '.join(buffer))

        # Use double newline for paragraphs, as in your original formatting
        return "\n\n".join(paragraphs)

    final_text = smart_paragraph_formatting(cleaned)

    # Only trigger TTS if body text is significantly different
    if final_text.strip() != globalVariables.text_ocr.strip():
        globalVariables.text_ocr = final_text
        globalVariables.already_talked = False
        return True # Indicate that new text was detected

    return False # Indicate no new text was detected