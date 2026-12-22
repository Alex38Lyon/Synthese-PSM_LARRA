######!/usr/bin/env python

# Copyright (c) 2020 Xavier Robert <xavier.robert@ird.fr>
# SPDX-License-Identifier: GPL-3.0-or-later
# Modifié Alex 2026 12 22

"""
Functions to work on vtopo data to be able to write them in the Therion format
By Xavier Robert
Lima, 2016.06.21

USAGE :
  - They are normally used by other scripts


INPUTS:
        The inputs are in the script file, in the "# Define data to analysis" section.
        The different arguments are described.

"""

###### To DO :  #######
#    - Take in account the 'I' (extended elevation) inverse option in vtopo file --> set extend right/left
###### End To DO #######


# This to be sure that the result of the division of integers is a real, not an integer
# from __future__ import unicode_literals
# Import modules


############################################################################
def read_vtopo_header(lines):
    """
    Function to read header from vtopofile

    INPUTS:
            lines: file .tro read by the fonction lines = readlines(file_vtopo)

    OUTPUTS (all are strings):
            cavename    : Name of the cave
            coordinates : Entrance coordinates
            coordsyst   : Coordinates system to set the entrance coordinates
            club        : Name of the group that explored the cave
            entrance    : Entrance of the cave
            versionfle  : Vtopo version that has been used to produce the vtopofile

    USAGE:
            cavename, coordinates, coordsyst, club, entrance, versionfle = read_vtopo_header(lines)

    Author: Xavier Robert, Lima 2016/06/27

    License: CCby-nc
    """

    # coord_dict: French Lambert system. To find number of your system, see extern/proj4/nad/epsg
    #             file in the therion source distribution. You can add your own lines/systems
    # [Note Alex: ajout des systèmes compatibles VTopo]
    coord_dict = {
        "SWISS": "EPSG:21780",
        "LT72": "EPSG:31300",
        "LT93": "EPSG:2154",
        "LT1": "EPSG:27571",
        "LT2": "EPSG:27572",
        "LT2E": "EPSG:27572",
        "LT3": "EPSG:27573",
        "LT4": "EPSG:27574",
        "UTM30": "EPSG:32630",
        "UTM31": "EPSG:32631",
        "UTM32": "EPSG:32632",
        "UTM42": "EPSG:32642",
        "UTM30E": "EPSG:23030",
        "UTM31E": "EPSG:23031",
        "UTM32E": "EPSG:23032",
    }

    cavename = ""
    club = ""
    coordtro = ""
    coordinates = ["0.0", "0.0", "0.0"]

    for line in lines:
        if line.startswith("Version"):
            versionfle = line[1].replace("\n", "").rstrip("\n\r").split(" ")

        if line.startswith("Trou"):
            # read Trou
            (cavename, xcoord, ycoord, alt, coordtro) = line[5:].replace("\n", "").rstrip("\n\r").split(",")
            xcoord = "{:.2f}".format(float(xcoord) * 1000)  # noqa: UP032
            ycoord = "{:.2f}".format(float(ycoord) * 1000)  # noqa: UP032
            alt = "{:.2f}".format(float(alt) * 1)  # noqa: UP032
            coordinates = [xcoord, ycoord, alt]

        # read club
        if line.startswith("Club"):
            club = line[5:].replace("\n", "")

        # read entrance name
        if line.startswith("Entree"):
            entrance = line[7:].replace("\n", "")

    if coordtro in coord_dict:  # noqa: SIM401
        # Rewrite the coordinate system to be read by Therion
        # French Lambert system. To find number of your system, see extern/proj4/nad/epsg file in the therion source distribution. You can add you own lines/systems
        coordsyst = coord_dict[coordtro]

    else:
        coordsyst = None

    return cavename, coordinates, coordsyst, club, entrance, versionfle


############################################################################
def read_settings(line):
    """
    Function to read the line that define the settings of the survey session :
      intruments, directions, units, calibrations,...

    INPUTS:
            line     : string extractd from the .tro file that contains the information on the survey session

    OUTPUTS:
            settings : list of strings with all the measurments settings
            comments : string that correspond to the end of the string "Line"
                       that do not correspond to the settings
    USAGE:
            settings, comments = read_settings(line)

    Author: Xavier Robert, Lima 2016/06/27

    License: CCby-nc
    """
    # Question: Do we have to update the code in function of the vtopo version number?
    param = line[6:].rstrip("\n\r").split(" ")
    k = 9
    # k = 6
    if "Topof" in param[:k]:
        k = k + 1

    if "Prof" in param[:k] or "Deniv" in param[:k]:
        k = k - 1

        # Transformation de l'avant-dernier champ s'il correspond à une date jj/mm/aaaa
    if "/" in param[k - 1]:
        try:
            jj, mm, aaaa = param[k - 1].split("/")
            param[k - 1] = f"{aaaa} {mm} {jj}"
        except ValueError:
            pass  # ne rien faire si la date est mal formée

    settings = param[:k]
    # commentst = param[k+2:]
    commentst = param[k:]
    comments = " ".join(str(elem) for elem in commentst)

    # ucomments=comments.decode('us-ascii', errors = 'replace')
    # print ucomments

    return settings, comments  # .encode('utf-8', errors = "replace")


############################################################################
def read_data(lines, settings, j, iline):
    """
    Function to read the data from the line

    INPUTS:
            lines    : file .tro read by the fonction lines = readlines(file_vtopo)
            settings : list of strings with all the measurments settings;
                       output of the function read_settings
            j        : number of the line that corresponds to the settings line in the list "lines"
            iline    : list of line numbers that correspond to the different settings line in the list "lines"

    OUTPUTS:
            data     : list of lists of data (string format)

    USAGE:
            data = read_data(lines, settings, j, iline)

    Author: Xavier Robert, Lima 2016/06/27

    License: CCby-nc
    """

    data = []
    # check if we are at the end of the iline file or not !
    if iline.index(j) < len(iline) - 1:
        for i in range(j + 1, iline[iline.index(j) + 1]):
            datal = [x for x in lines[i].replace("\n", "").rstrip("\n\r").split(" ") if x != ""]
            data.append(datal)
    else:
        i = j + 1
        while 1:
            if "Configuration" in lines[i]:
                break
            else:
                datal = [x for x in lines[i].replace("\n", "").rstrip("\n\r").split(" ") if x != ""]
                data.append(datal)
                i += 1
    # remove white lines in datao
    data = [x for x in data if x != []]

    return data


############################################################################
def convert_text(lines):
    """
    Fonction to convert characters encoding...
    The problem is that .tro files are encode with strange Windows settings,
    and the accentuation is not well understood by other systems

    Bug, that is not working well

    INPUTS:
            lines :
    OUTPUTS:


    USAGE:
            lines = convert_text(lines)

    Author: Xavier Robert, Lima 2016/06/27

    License: CCby-nc
    """
    dictcaract = {"\xe8": "è", "\xe0": "à", "\xe9": "é", "\xe0": "à", "\xf9": "ù", "\xea": "ê", "\xeb": "ë", "\xf1": "ñ", "\xfb": "û", "\xee": "î", "\xef": "ï"}  # noqa: F601

    for line in lines:
        # for line in lines.decode('cp1252'):
        # line = line.decode('cp1252')
        # windows = latin-1 ? cp-1252 ? cp1252 ? mbcs ?
        for elem in dictcaract:  # noqa: PLC0206
            # print line
            if elem in line:
                line = line.replace(elem, dictcaract[elem])

    return lines


############################################################################
if __name__ == "__main__":
    """
	Function to test sub-functions
	"""
    from datathwritetools import writecenterlineheader, writedata, writeheader_th

    fle_tro_fnme = "Test.tro"
    fle_th_fnme = "test.th"
    icomments = True
    thlang = "fr"
    cavename = "cave"

    # open tro file
    fle_tro = open(fle_tro_fnme, "rU")  # noqa: SIM115
    # open new th file
    fle_th = open(cavename.replace(" ", "_") + "/Data/" + fle_th_fnme, "w")  # noqa: SIM115

    # read the tro file
    lines = fle_tro.readlines()
    lines = convert_text(lines)

    # read the header
    # cavename, coordinates, coordtro, club, entrance = read_vtopo_header(fle_tro)
    cavename, coordinates, coordsyst, club, entrance, versionfle = read_vtopo_header(lines)

    writeheader_th(fle_th, cavename, entrance)

    # read line to line and find the Param
    i = 0
    iline = []
    dataold = []

    # get line numbers of the lines beginning with 'Param'
    for line in lines:
        # print i
        # print i, line.replace('\n', '')
        if "Param" in line:
            iline.append(i)
        i += 1  # noqa: SIM113

    for j in iline:
        # read the settings of the survey
        settings, comments = read_settings(lines[j].replace("\n", ""))
        data = read_data(lines, settings, j, iline)

        # write centerline header
        writecenterlineheader(fle_th, entrance, settings, comments, data, coordsyst, coordinates, club, icomments, thlang)
        # write the data to the .th file
        writedata(fle_th, settings, data, dataold)

        fle_th.write("\n\tendcenterline\n")
        dataold = data

    fle_th.write("\nendsurvey\n")

    fle_tro.close  # noqa: B018
    fle_th.close  # noqa: B018
