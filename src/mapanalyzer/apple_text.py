"""Read a PNG from stdin. The optional macOS Vision bridge is isolated from the window."""

import json
import sys

import Vision
from Foundation import NSData, NSDictionary


def main():
    data = sys.stdin.buffer.read()
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    languages = ["ja-JP", "en-US"]
    if hasattr(request, "supportedRecognitionLanguagesAndReturnError_"):
        supported, err = request.supportedRecognitionLanguagesAndReturnError_(None)
        if not err:
            languages = [lang for lang in languages if lang in supported] or ["en-US"]
    request.setRecognitionLanguages_(languages)
    request.setUsesLanguageCorrection_(True)
    request.setMinimumTextHeight_(0.003)
    request.setCustomWords_(sys.argv[1:])
    raw = NSData.dataWithBytes_length_(data, len(data))
    handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(raw, NSDictionary.dictionary())
    ok, _ = handler.performRequests_error_([request], None)
    if not ok:
        sys.exit(1)
    lines = []
    for observation in request.results():
        best = observation.topCandidates_(1)
        if best:
            box = observation.boundingBox()
            x = box.origin.x + box.size.width / 2
            y = 1 - box.origin.y - box.size.height / 2
            lines.append([str(best[0].string()), x, y])
    print(json.dumps([languages, lines]))


if __name__ == "__main__":
    main()
