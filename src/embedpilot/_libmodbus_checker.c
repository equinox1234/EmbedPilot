/* Independent verification for the public libmodbus #756 timeout case. */
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/select.h>
#include <sys/socket.h>

static int wait_result;
static int socket_checks;
int check_connect(void);

int fixture_connect(int fd, const struct sockaddr *addr, socklen_t len)
{
    (void) fd;
    (void) addr;
    (void) len;
    errno = EINPROGRESS;
    return -1;
}

int fixture_select(int nfds, fd_set *rd, fd_set *wr, fd_set *ex, struct timeval *timeout)
{
    (void) nfds;
    (void) rd;
    (void) wr;
    (void) ex;
    (void) timeout;
    if (wait_result < 0) {
        errno = EINTR;
    }
    return wait_result;
}

int fixture_getsockopt(int fd, int level, int option, void *value, socklen_t *len)
{
    (void) fd;
    (void) level;
    (void) option;
    (void) value;
    (void) len;
    socket_checks++;
    return -1;
}

int main(int argc, char **argv)
{
    if (argc != 2) {
        return 2;
    }
    int expected;
    if (strcmp(argv[1], "default") == 0) {
        wait_result = 0;
        expected = ETIMEDOUT;
    } else if (strcmp(argv[1], "explicit") == 0) {
        wait_result = -1;
        expected = EINTR;
    } else {
        return 2;
    }
    int result = check_connect();
    int actual = errno;
    printf("wait=%d expected_errno=%d actual_errno=%d\n", wait_result, expected, actual);
    return result != -1 || actual != expected || socket_checks != 0;
}
