package com.fpl26.rw;

import com.fpl26.rw.dto.EditRequest;
import com.fpl26.rw.dto.EditResponse;

import java.util.List;

public final class EditService {
    public EditResponse describeShell(EditRequest request) {
        return new EditResponse(request.editId, false, List.of(), "Edit planning is owned by later phases");
    }
}
