#include <stdio.h>

// Syntactically correct, but semantically wrong:
// CodeOK's semantic phase should find 5 errors.
int square(int n) {
    return n * n;
}

int main() {
    int x = 10;
    int x = 20;
    int y = "hello";
    int z = square(2, 3);
    total = x + y;
    printf("%d\n", missing);
    return 0;
}
