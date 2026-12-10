/* Synthetic frame helpers for retrieval evaluation. */
unsigned frame_minimum_payload(void) {
    return 2;
}

int frame_payload_fits(unsigned payload_length) {
    return payload_length <= 252;
}

unsigned frame_payload_length(unsigned frame_length) {
    return frame_length >= 2 ? frame_length - 2 : 0;
}
