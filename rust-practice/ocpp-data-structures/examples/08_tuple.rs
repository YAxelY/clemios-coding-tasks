// Run with: cargo run --example 08_tuple
fn main() {
    let answer = ("Accepted", 300); // two values, two different types
    println!("status = {}, interval = {}", answer.0, answer.1);

    let (status, interval) = answer; // unpack into two variables
    println!("{status} / {interval}");
}
