// Run with: cargo run --example 11_enum_match
#[derive(Debug)]
enum RegistrationStatus {
    Accepted,
    Pending,
    Rejected,
}

fn main() {
    let answers = [
        RegistrationStatus::Accepted,
        RegistrationStatus::Pending,
        RegistrationStatus::Rejected,
    ];
    for status in answers {
        let wait = match status {
            RegistrationStatus::Accepted => 300,
            RegistrationStatus::Pending => 5,
            RegistrationStatus::Rejected => 60,
        };
        println!("{status:?} -> wait {wait} s");
    }
}
