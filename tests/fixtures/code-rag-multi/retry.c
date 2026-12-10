/* Synthetic retry policy for retrieval evaluation. */
unsigned retry_default_attempts(void) {
    return 3;
}

int retry_can_retry(unsigned used_attempts) {
    return used_attempts < retry_default_attempts();
}

unsigned retry_delay_ms(unsigned attempt) {
    return 100u << (attempt < 5 ? attempt : 5);
}
