/*
 My first Rust program.
 Everything between these two markers is a comment: the compiler ignores it.
*/

fn main() {
    println!("Hello, world!"); // prints the text, then goes to a new line
    println!("Bonjour Aubin, ça va ?");

    // Special characters: \t = tabulation, \n = new line
    println!("Aubin\tCSMS trainee\nNext: variables");

    let name = "Aubin"; // a variable (next lesson)
    println!("See you tomorrow, {name}!");
}
