#include <stdio.h>

// An invalid MiniC program: CodeOK should find 4 syntax errors,
// one per marked line, and recover after each of them.
int main() {
    int x = 10
    int y = 20;
    int z = ;
    if x > 5) {
        printf("big\n");
    }
    while (x > 0) {
        x = x - 1
    }
    return 0;
}
