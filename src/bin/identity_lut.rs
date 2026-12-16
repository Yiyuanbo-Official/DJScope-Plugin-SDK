mod common;
// R changes fastest. This tiny .cube tests the handoff without a creative look.
const IDENTITY: &[u8] = b"LUT_3D_SIZE 2
0 0 0
1 0 0
0 1 0
1 1 0
0 0 1
1 0 1
0 1 1
1 1 1
";
fn main() -> Result<(), Box<dyn std::error::Error>> {
    common::run("com.example.identity-lut", Some(IDENTITY))
}
