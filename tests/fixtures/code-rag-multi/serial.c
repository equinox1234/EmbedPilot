/* Synthetic serial configuration for retrieval evaluation. */
unsigned serial_default_baud(void) {
    return 9600;
}

int serial_validate_baud(unsigned baud_rate) {
    return baud_rate == 9600 || baud_rate == 115200;
}

unsigned serial_current_baud(void) {
    return serial_default_baud();
}
