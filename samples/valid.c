#include <stdio.h>

// A valid MiniC program: CodeOK should report no errors.
int factorial(int n) {
    if (n <= 1) {
        return 1;
    }
    return n * factorial(n - 1);
}

int main() {
    int numbers[5] = {1, 2, 3, 4, 5};
    int sum = 0;
    float average = 0.0;

    for (int i = 0; i < 5; i++) {
        sum += numbers[i];
    }
    average = sum / 5.0;

    if (average >= 3.0 && sum != 0) {
        printf("Sum = %d, average = %f\n", sum, average);
    } else {
        printf("Small sum\n");
    }

    int fact = factorial(5);
    while (fact > 100) {
        fact = fact - 10;
        if (fact == 110) {
            break;
        }
    }

    /* Block comments are
       handled by the lexer. */
    return 0;
}
