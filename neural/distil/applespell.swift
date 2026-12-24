// Apple's spellchecker as a corrector (neural/distil/corrector.py): macOS NSSpellChecker, the
// Mac counterpart of iOS UITextChecker. Reads one answer per line on stdin, writes a JSON list
// of the corrected answers: every word the checker flags (English) replaced by its first guess,
// left alone when it has none.
//
//     swift neural/distil/applespell.swift < answers.txt
import AppKit
import Foundation

let checker = NSSpellChecker.shared
let language = "en"
checker.automaticallyIdentifiesLanguages = false
_ = checker.setLanguage(language)
let tag = NSSpellChecker.uniqueSpellDocumentTag()

func correct(_ text: String) -> String {
    var s = text as NSString
    var start = 0
    while start < s.length {
        let r = checker.checkSpelling(of: s as String, startingAt: start, language: language,
                                      wrap: false, inSpellDocumentWithTag: tag, wordCount: nil)
        if r.location == NSNotFound || r.length == 0 { break }
        let guesses = checker.guesses(forWordRange: r, in: s as String, language: language,
                                      inSpellDocumentWithTag: tag) ?? []
        if let g = guesses.first {
            s = s.replacingCharacters(in: r, with: g.lowercased()) as NSString
            start = r.location + (g as NSString).length
        } else {
            start = r.location + r.length
        }
    }
    return s as String
}

var out: [String] = []
while let line = readLine(strippingNewline: true) {
    out.append(correct(line))
}
let data = try! JSONSerialization.data(withJSONObject: out, options: [])
FileHandle.standardOutput.write(data)
