//! compare INPUT ANSWERS [EVERY] : asks atuin-common's public search about each text of INPUT and writes the answers as bytes.
//! The same file is built against both source trees. Per text: 1 byte yes or no from contains_secret, 4 bytes length
//! (little end first), then the text as redact gives it back. EVERY takes only each EVERYth text.
use std::io::{BufWriter, Write};

use atuin_common::secrets::{contains_secret, redact};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let every: usize = args.get(3).map_or(1, |n| n.parse().expect("a number"));
    let data = std::fs::read(&args[1]).expect("the input file");
    let mut out = BufWriter::new(std::fs::File::create(&args[2]).expect("the answers file"));
    println!("built for {} {}", std::env::consts::OS, std::env::consts::ARCH);
    #[cfg(target_arch = "x86_64")]
    println!("processor offers ssse3 {} avx2 {}", std::arch::is_x86_feature_detected!("ssse3"), std::arch::is_x86_feature_detected!("avx2"));
    #[cfg(target_arch = "aarch64")]
    println!("processor offers neon {}", std::arch::is_aarch64_feature_detected!("neon"));
    // Head answers the first four short texts of a process in the old way: they are spent here, and a fifth starts the new way.
    for text in ["one", "two", "three", "four", "five"] {
        assert!(!contains_secret(text), "a warm-up text");
    }
    println!("five warm-up texts done, the counted texts start");
    eprintln!("COUNTED TEXTS START");
    let (mut at, mut number, mut asked, mut yes, mut changed) = (0, 0, 0u64, 0u64, 0u64);
    while at < data.len() {
        let len = u32::from_le_bytes(data[at..at + 4].try_into().expect("four bytes")) as usize;
        let text = std::str::from_utf8(&data[at + 4..at + 4 + len]).expect("utf-8");
        at += 4 + len;
        if number % every == 0 {
            let found = contains_secret(text);
            let left = redact(text);
            out.write_all(&[u8::from(found)]).expect("write");
            out.write_all(&u32::try_from(left.len()).expect("length").to_le_bytes()).expect("write");
            out.write_all(left.as_bytes()).expect("write");
            asked += 1;
            yes += u64::from(found);
            changed += u64::from(left != text);
        }
        number += 1;
    }
    out.flush().expect("write");
    println!("ANSWERS DONE: texts asked {asked}, yes {yes}, changed by redact {changed}");
}
