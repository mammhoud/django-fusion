// Build script for pyo3 extension module
// This ensures pyo3 can find the Python library and headers

fn main() {
    // Tell pyo3 to use the current Python interpreter
    if std::env::var("PYO3_PYTHON").is_err() {
        // Try to find python3
        if let Ok(output) = std::process::Command::new("which").arg("python3").output() {
            if let Ok(path) = String::from_utf8(output.stdout) {
                let path = path.trim();
                if !path.is_empty() {
                    println!("cargo:rustc-env=PYO3_PYTHON={}", path);
                }
            }
        }
    }
    
    // Print pyo3 config for debugging
    println!("cargo:rerun-if-env-changed=PYO3_PYTHON");
}