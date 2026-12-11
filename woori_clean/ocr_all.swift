import Foundation
import Vision
import AppKit

let args = Array(CommandLine.arguments.dropFirst())
let fm = FileManager.default
var records: [[String: Any]] = []

for dir in args {
    let urls = (try? fm.contentsOfDirectory(at: URL(fileURLWithPath: dir), includingPropertiesForKeys: nil))?
        .filter { $0.pathExtension.lowercased() == "png" }
        .sorted { $0.lastPathComponent < $1.lastPathComponent } ?? []
    for url in urls {
        guard let img = NSImage(contentsOf: url),
              let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { continue }
        let req = VNRecognizeTextRequest()
        req.recognitionLanguages = ["ko-KR", "en-US"]
        req.recognitionLevel = .accurate
        req.usesLanguageCorrection = true
        let handler = VNImageRequestHandler(cgImage: cg)
        try? handler.perform([req])
        var lines: [[String: Any]] = []
        for obs in req.results ?? [] {
            guard let c = obs.topCandidates(1).first else { continue }
            let b = obs.boundingBox
            lines.append([
                "x": b.minX, "y": b.minY, "w": b.width, "h": b.height,
                "s": c.string, "c": c.confidence
            ])
        }
        records.append(["file": url.lastPathComponent, "w": cg.width, "h": cg.height, "lines": lines])
        FileHandle.standardError.write("ocr \(records.count) \(url.lastPathComponent)\n".data(using: .utf8)!)
    }
}
let data = try! JSONSerialization.data(withJSONObject: records, options: [])
FileHandle.standardOutput.write(data)
