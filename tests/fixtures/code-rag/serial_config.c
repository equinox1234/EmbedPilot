/* A UTF-8 comment: 串口配置 */
int default_baud_rate(void);

static int default_baud_rate_impl(void) {
    return 9600;
}

int default_baud_rate(void) {
    return default_baud_rate_impl();
}
