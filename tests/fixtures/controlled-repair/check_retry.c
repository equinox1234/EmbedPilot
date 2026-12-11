#include <stdio.h>
#include <string.h>

int retry_limit(int configured);

int main(int argc, char **argv)
{
    if (argc != 2) {
        return 2;
    }
    int configured;
    if (strcmp(argv[1], "default") == 0) {
        configured = -1;
    } else if (strcmp(argv[1], "explicit") == 0) {
        configured = 5;
    } else {
        return 2;
    }
    int expected = configured < 0 ? 3 : configured;
    int actual = retry_limit(configured);
    printf("%s: expected=%d actual=%d\n", argv[1], expected, actual);
    return actual != expected;
}
