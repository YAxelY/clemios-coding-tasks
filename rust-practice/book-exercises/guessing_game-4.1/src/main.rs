use rand::prelude::*;
use std::cmp::Ordering;
use std::io;

fn main() {
    let secret_number: u32 = rand::rng().random_range(1..=100);
    //println!("the secret number is: {}", secret_number);

    loop {
        println!("Please input your guess.");
        let mut guess = String::new();
        io::stdin()
            .read_line(&mut guess)
            .expect("Failed to read line");

        let guess: u32 = match guess.trim().parse(){
            Ok(num) => num,
            Err(_) => continue,
        };

        let msg = match guess.cmp(&secret_number) {
            Ordering::Less => "Too small!",
            Ordering::Greater => "Too big!",
            Ordering::Equal => {
                println!("You win!");
                break;
            }
        };
        println!("{}", msg);
    }
}
