mod common;
fn main() -> Result<(), Box<dyn std::error::Error>> {
    common::run("com.example.capture-once", None)
}
